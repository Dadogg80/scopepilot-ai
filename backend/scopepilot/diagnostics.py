"""Diagnostics for the dashboard: what the API has verified, and what it has not.

Two tiers, both with fixed checks (no caller input reaches a check):

- Routine checks (GET /diagnostics): local only, no remote calls. Cached for 30 s.
- Deep checks (POST /diagnostics/deep): bounded, read-only remote checks: a token
  request, Foundry metadata reads, a Speech endpoint reachability probe and a temporary
  file probe on a mounted run volume. No LLM calls, no transcription, no audio.
  Process-local single-flight and a 60 s minimum interval between starts. Results
  are kept for 300 s and then reported as stale.

A status is only ever set by an actual check, or as an explicit unknown or planned.
Nothing here returns secrets, endpoints, hostnames, raw exception text or topology.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests
from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ClientAuthenticationError, HttpResponseError, ResourceNotFoundError
from azure.identity import CredentialUnavailableError, ManagedIdentityCredential

from .config import setting
from .transcription import TranscriptionError, speech_endpoint

logger = logging.getLogger("scopepilot.diagnostics")

HEALTHY, DEGRADED, UNHEALTHY, UNKNOWN, PLANNED = "healthy", "degraded", "unhealthy", "unknown", "planned"

ROUTINE_TTL_SECONDS = 30.0
DEEP_TTL_SECONDS = 300.0
DEEP_MIN_INTERVAL_SECONDS = 60.0
# Each remote call has at most CONNECT + READ seconds, with retries disabled.
REMOTE_CONNECT_SECONDS = 1
REMOTE_READ_SECONDS = 2
SPEECH_TIMEOUT = (REMOTE_CONNECT_SECONDS, REMOTE_READ_SECONDS)  # requests: (connect, read)
AGENT_PAGE_SIZE = 100  # the documented page maximum; only the first page is read
# The probes run together in a fixed pool. The run never waits longer than the deadline.
DEEP_WORKERS = 5
DEEP_DEADLINE_SECONDS = 8.0  # leaves margin below the 10 s proxy/serverless request cap
FOUNDRY_SCOPE = "https://ai.azure.com/.default"
MI_NOT_CONFIGURED = "managed_identity_not_configured"
# The nine required agents of V4 (docs/03-Agent-Architecture.md, table 01-09). Configuration cannot
# disable them: setting() falls back to the default for an empty value.
REQUIRED_AGENTS = (
    ("ORCHESTRATOR_AGENT_NAME", "orchestrator-agent"),
    ("MEETING_AGENT_NAME", "meeting-intelligence-agent"),
    ("SCOPE_AGENT_NAME", "scope-requirements-agent"),
    ("SOLUTION_ARCHITECT_AGENT_NAME", "solution-architect-agent"),
    ("ESTIMATION_AGENT_NAME", "estimation-agent"),
    ("RESOURCE_PLANNING_AGENT_NAME", "resource-planning-agent"),
    ("FINANCIAL_AGENT_NAME", "financial-agent"),
    ("RISK_QUALITY_AGENT_NAME", "risk-quality-agent"),
    ("PROPOSAL_AGENT_NAME", "proposal-agent"),
)
SPEECH_METHOD = "https_reachability_only"
NOT_CONFIGURED = "not_configured"

FRONTEND = "frontend_vercel"
FASTAPI = "fastapi_backend"
ACA = "azure_container_apps"
ACR = "azure_container_registry"
DOCKER = "docker_runtime_image_metadata"
IDENTITY = "managed_identity"
FOUNDRY = "microsoft_foundry"
AGENTS = "foundry_agents_model_deployment"
SPEECH = "azure_ai_speech"
INSIGHTS = "application_insights"
FILES = "azure_files_persistence"
POSTGRES = "postgresql"

# Fixed texts: never built from configuration, errors or request data.
DESCRIPTIONS = {
    FRONTEND: "Dashboard frontend runtime.",
    FASTAPI: "Backend API process answering requests.",
    ACA: "Container hosting of the backend.",
    ACR: "Container registry holding the backend image.",
    DOCKER: "Container runtime and image metadata of the backend.",
    IDENTITY: "Managed identity token issuance for Azure AI services.",
    FOUNDRY: "Microsoft Foundry project access.",
    AGENTS: "Required Foundry agents and the chat model deployment.",
    SPEECH: "Azure AI Speech endpoint reachability only; no speech request is made.",
    INSIGHTS: "Application Insights telemetry export.",
    FILES: "Persistent run-state storage on a mounted volume.",
    POSTGRES: "PostgreSQL database (planned, not yet in use).",
}


@dataclass(frozen=True)
class CheckRecord:
    id: str
    status: str
    checked_at: str | None
    latency_ms: int | None
    description: str
    verification_method: str
    stale: bool = False


Probe = Callable[[Path], tuple[str, str]]  # returns (status, verification_method)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _deadline_record(check_id: str) -> CheckRecord:
    """A probe that had not returned by the deadline: its result is unknown, never guessed."""
    return CheckRecord(
        id=check_id,
        status=UNKNOWN,
        checked_at=_now(),
        latency_ms=round(DEEP_DEADLINE_SECONDS * 1000),
        description=DESCRIPTIONS[check_id],
        verification_method="deadline_exceeded",
    )


def _classify(error: Exception) -> str:
    """Refusals and missing items are findings. Forbidden or unclear answers cannot be verified."""
    if isinstance(error, (ClientAuthenticationError, CredentialUnavailableError, ResourceNotFoundError)):
        return UNHEALTHY
    if isinstance(error, HttpResponseError) and error.status_code == 404:
        return UNHEALTHY
    return UNKNOWN  # 401, 403, timeouts and anything else: this check could not verify it


def _remote_options() -> dict:
    """Per-call limits: each remote operation has an explicit connect and read timeout."""
    return {"connection_timeout": REMOTE_CONNECT_SECONDS, "read_timeout": REMOTE_READ_SECONDS}


def _project(endpoint: str, credential) -> AIProjectClient:
    """One attempt per call, with the same short limits. The SDK does not retry for us."""
    return AIProjectClient(
        endpoint=endpoint,
        credential=credential,
        allow_preview=True,
        retry_total=0,
        connection_timeout=REMOTE_CONNECT_SECONDS,
        read_timeout=REMOTE_READ_SECONDS,
    )


def _measure(check_id: str, probe: Probe, runs: Path) -> CheckRecord:
    started = time.perf_counter()
    checked_at = _now()
    try:
        status, method = probe(runs)
    except Exception as error:  # the probe failed in an unexpected way: say so, never why
        logger.warning("Diagnostic %s failed: %s", check_id, type(error).__name__)
        status, method = UNKNOWN, "check_error"
    if status == PLANNED:  # nothing was checked, so there is no time or latency to report
        return CheckRecord(check_id, PLANNED, None, None, DESCRIPTIONS[check_id], method)
    return CheckRecord(
        id=check_id,
        status=status,
        checked_at=checked_at,
        latency_ms=round((time.perf_counter() - started) * 1000),
        description=DESCRIPTIONS[check_id],
        verification_method=method,
    )


# Routine probes: local facts only.

def _routine_frontend(_: Path) -> tuple[str, str]:
    return UNKNOWN, "not_observable_from_api"


def _routine_fastapi(_: Path) -> tuple[str, str]:
    return HEALTHY, "in_process_response"


def _routine_not_queried(_: Path) -> tuple[str, str]:
    return UNKNOWN, "control_plane_not_queried"


def _routine_docker(_: Path) -> tuple[str, str]:
    return UNKNOWN, "image_metadata_not_read"


def _routine_identity(_: Path) -> tuple[str, str]:
    return UNKNOWN, "token_not_requested"


def _routine_foundry(_: Path) -> tuple[str, str]:
    if not setting("FOUNDRY_PROJECT_ENDPOINT"):
        return UNKNOWN, NOT_CONFIGURED
    return UNKNOWN, "config_present_not_contacted"


def _routine_agents(_: Path) -> tuple[str, str]:
    return UNKNOWN, "not_queried_in_routine"


def _routine_speech(_: Path) -> tuple[str, str]:
    try:
        speech_endpoint()
    except TranscriptionError:
        return UNKNOWN, NOT_CONFIGURED
    return UNKNOWN, "config_present_not_contacted"


def _routine_insights(_: Path) -> tuple[str, str]:
    return UNKNOWN, "exporter_not_verified"


def _routine_files(runs: Path) -> tuple[str, str]:
    if os.path.ismount(runs):
        return UNKNOWN, "mount_detected_probe_deferred"
    return UNKNOWN, "no_mount_detected"


def _routine_postgres(_: Path) -> tuple[str, str]:
    return PLANNED, "not_implemented"


# Deep probes: fixed, read-only, bounded. Each one call at most.

def _identity_credential() -> ManagedIdentityCredential | None:
    """The container's managed identity, with bounded calls. No CLI or developer login is ever used."""
    if not setting("IDENTITY_ENDPOINT"):
        return None
    return ManagedIdentityCredential(
        retry_total=0, connection_timeout=REMOTE_CONNECT_SECONDS, read_timeout=REMOTE_READ_SECONDS
    )


def _deep_identity(_: Path) -> tuple[str, str]:
    credential = _identity_credential()
    if credential is None:
        return UNKNOWN, MI_NOT_CONFIGURED
    try:
        with credential:
            credential.get_token(FOUNDRY_SCOPE)
    except Exception as error:
        return _classify(error), "token_request"
    return HEALTHY, "token_request"


def _deep_foundry(_: Path) -> tuple[str, str]:
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        return UNKNOWN, NOT_CONFIGURED
    credential = _identity_credential()
    if credential is None:
        return UNKNOWN, MI_NOT_CONFIGURED
    try:
        with credential, _project(endpoint, credential) as project:
            next(iter(project.agents.list(limit=1, **_remote_options())), None)  # metadata read only
    except Exception as error:
        return _classify(error), "agent_metadata_list"
    return HEALTHY, "agent_metadata_list"


def _deep_agents(_: Path) -> tuple[str, str]:
    """One agent-list page (at most 100 agents) and one deployment lookup. Nothing is started."""
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    deployment = setting("MODEL_DEPLOYMENT_NAME")
    if not endpoint or not deployment:
        return UNKNOWN, NOT_CONFIGURED
    credential = _identity_credential()
    if credential is None:
        return UNKNOWN, MI_NOT_CONFIGURED
    required = {setting(variable, default) for variable, default in REQUIRED_AGENTS}
    try:
        with credential, _project(endpoint, credential) as project:
            pages = project.agents.list(limit=AGENT_PAGE_SIZE, **_remote_options()).by_page()
            first_page = next(pages, iter(()))  # the only page that is read
            seen = {agent.name for agent in first_page}
            if not required <= seen:
                # Missing on this page is only proof of absence when there is no next page.
                if getattr(pages, "continuation_token", "unknown"):
                    return UNKNOWN, "agent_list_truncated"
                return UNHEALTHY, "required_agents_missing"
            try:
                project.deployments.get(deployment, **_remote_options())
            except HttpResponseError as error:
                if error.status_code == 403:  # no read access to deployments: say so, do not guess
                    return UNKNOWN, "deployment_metadata_forbidden"
                raise
    except Exception as error:
        return _classify(error), "agent_and_deployment_metadata"
    return HEALTHY, "agent_and_deployment_metadata"


def _deep_speech(_: Path) -> tuple[str, str]:
    try:
        url = speech_endpoint()
    except TranscriptionError:
        return UNKNOWN, NOT_CONFIGURED
    try:
        # Reachability only: no token, no body, no redirects, and no speech request.
        with requests.get(url, timeout=SPEECH_TIMEOUT, allow_redirects=False, stream=True) as response:
            code = response.status_code
    except requests.RequestException:
        return UNHEALTHY, SPEECH_METHOD
    if code < 400:
        return HEALTHY, SPEECH_METHOD
    if code >= 500:
        return DEGRADED, SPEECH_METHOD
    return UNKNOWN, SPEECH_METHOD  # reachable, but not authorized or validated (401, 403, 404, ...)


def _deep_files(runs: Path) -> tuple[str, str]:
    """Only a real mount is probed. The probe file is written and removed inside that mount."""
    if not os.path.ismount(runs):
        return UNKNOWN, "no_mount_detected"
    probe = runs / f".diagnostics-probe-{uuid4().hex}"
    payload = b"scopepilot-diagnostics"
    try:
        probe.write_bytes(payload)
        matches = probe.read_bytes() == payload
        probe.unlink()
    except OSError:
        with suppress(OSError):
            probe.unlink(missing_ok=True)
        return UNHEALTHY, "temporary_file_probe"
    return (HEALTHY if matches else UNHEALTHY), "temporary_file_probe"


ROUTINE_PROBES: tuple[tuple[str, Probe], ...] = (
    (FRONTEND, _routine_frontend),
    (FASTAPI, _routine_fastapi),
    (ACA, _routine_not_queried),
    (ACR, _routine_not_queried),
    (DOCKER, _routine_docker),
    (IDENTITY, _routine_identity),
    (FOUNDRY, _routine_foundry),
    (AGENTS, _routine_agents),
    (SPEECH, _routine_speech),
    (INSIGHTS, _routine_insights),
    (FILES, _routine_files),
    (POSTGRES, _routine_postgres),
)
DEEP_PROBES: tuple[tuple[str, Probe], ...] = (
    (IDENTITY, _deep_identity),
    (FOUNDRY, _deep_foundry),
    (AGENTS, _deep_agents),
    (SPEECH, _deep_speech),
    (FILES, _deep_files),
)


def overall_status(checks: Iterable[CheckRecord]) -> str:
    """Planned is ignored. Stale healthy is not current, so it counts as unknown."""
    seen = {
        UNKNOWN if check.stale and check.status == HEALTHY else check.status for check in checks
    } - {PLANNED}
    for status in (UNHEALTHY, DEGRADED, UNKNOWN, HEALTHY):
        if status in seen:
            return status
    return UNKNOWN


def _body(checks: list[CheckRecord]) -> dict:
    return {
        "generated_at": _now(),
        "overall_status": overall_status(checks),
        "checks": [asdict(check) for check in checks],
    }


class DiagnosticsBusy(RuntimeError):
    """A deep check is already running."""


class DiagnosticsRateLimited(RuntimeError):
    def __init__(self, retry_after: int) -> None:
        super().__init__("Wait before starting another deep check.")
        self.retry_after = retry_after


class Diagnostics:
    """Process-local state. Use one instance per process; tests create their own."""

    def __init__(
        self,
        routine: tuple[tuple[str, Probe], ...] = ROUTINE_PROBES,
        deep: tuple[tuple[str, Probe], ...] = DEEP_PROBES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._routine_probes = routine
        self._deep_probes = deep
        self._clock = clock
        self._state = threading.Lock()
        self._routine: tuple[float, list[CheckRecord]] | None = None
        self._deep: dict[str, tuple[float, CheckRecord]] = {}
        self._running = False
        self._last_start: float | None = None

    def report(self, runs: Path) -> dict:
        """Routine results, with the latest deep result for each check where one exists."""
        with self._state:
            now = self._clock()
            if self._routine is None or now - self._routine[0] >= ROUTINE_TTL_SECONDS:
                checks = [_measure(check_id, probe, runs) for check_id, probe in self._routine_probes]
                self._routine = (now, checks)
            merged = []
            for check in self._routine[1]:
                stored = self._deep.get(check.id)
                if stored is None:
                    merged.append(check)
                    continue
                stored_at, deep_check = stored
                merged.append(replace(deep_check, stale=now - stored_at >= DEEP_TTL_SECONDS))
            routine_ids = {check.id for check in self._routine[1]}
            for check_id, (stored_at, deep_check) in self._deep.items():
                if check_id not in routine_ids:
                    merged.append(replace(deep_check, stale=now - stored_at >= DEEP_TTL_SECONDS))
        return _body(merged)

    def deep(self, runs: Path) -> dict:
        """Run the fixed probes together, in a fixed pool, and answer within DEEP_DEADLINE_SECONDS.

        Every probe is bounded by its own transport timeouts, so the pool drains on its own. A probe
        that is still blocked at the deadline (for example a hung file mount, which Python cannot
        interrupt) is reported as unknown. The single-flight gate stays closed until it really ends.
        """
        with self._state:
            now = self._clock()
            if self._running:
                raise DiagnosticsBusy()
            if self._last_start is not None and now - self._last_start < DEEP_MIN_INTERVAL_SECONDS:
                remaining = DEEP_MIN_INTERVAL_SECONDS - (now - self._last_start)
                raise DiagnosticsRateLimited(max(1, math.ceil(remaining)))
            self._running = True
            self._last_start = now

        pool = ThreadPoolExecutor(max_workers=DEEP_WORKERS, thread_name_prefix="deep-check")
        futures: dict[str, Future] = {}
        try:
            for check_id, probe in self._deep_probes:
                futures[check_id] = pool.submit(_measure, check_id, probe, runs)
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            self._release()
            raise
        done, not_done = wait(list(futures.values()), timeout=DEEP_DEADLINE_SECONDS)
        pool.shutdown(wait=False, cancel_futures=True)  # never-started probes are dropped, not run late

        checks = [
            futures[check_id].result() if futures[check_id] in done else _deadline_record(check_id)
            for check_id in futures
        ]
        with self._state:
            stored_at = self._clock()
            self._deep.update({check.id: (stored_at, check) for check in checks})
        if not_done:
            self._release_when_finished(not_done)
        else:
            self._release()
        return self.report(runs)

    def _release(self) -> None:
        with self._state:
            self._running = False

    def _release_when_finished(self, futures: set[Future]) -> None:
        """Reopen the gate only once every still-running probe has really returned."""
        lock = threading.Lock()
        pending = len(futures)

        def finished(_: Future) -> None:
            nonlocal pending
            with lock:
                pending -= 1
                last = pending == 0
            if last:
                self._release()

        for future in futures:
            future.add_done_callback(finished)


service = Diagnostics()

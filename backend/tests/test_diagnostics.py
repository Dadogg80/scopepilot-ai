import json
import threading
import time
from types import SimpleNamespace

import pytest
import requests
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError
from azure.identity import CredentialUnavailableError

from scopepilot import diagnostics as d
from scopepilot.diagnostics import Diagnostics, DiagnosticsBusy, DiagnosticsRateLimited


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def fixed(status: str, method: str = "fake"):
    return lambda runs: (status, method)


def record(status: str, stale: bool = False):
    return d.CheckRecord(d.FASTAPI, status, None, 0, d.DESCRIPTIONS[d.FASTAPI], "fake", stale)


def checks_by_id(body: dict) -> dict:
    return {check["id"]: check for check in body["checks"]}


# Aggregation

def test_overall_status_ignores_planned_and_puts_the_worst_status_first():
    assert d.overall_status([record("planned"), record("healthy")]) == "healthy"
    assert d.overall_status([record("healthy"), record("unknown"), record("degraded")]) == "degraded"
    assert d.overall_status([record("unknown"), record("healthy"), record("unhealthy")]) == "unhealthy"
    assert d.overall_status([record("planned")]) == "unknown"
    assert d.overall_status([]) == "unknown"


def test_stale_healthy_is_never_reported_as_current_health():
    assert d.overall_status([record("healthy", stale=True)]) == "unknown"
    assert d.overall_status([record("healthy", stale=True), record("degraded")]) == "degraded"
    assert d.overall_status([record("unhealthy", stale=True)]) == "unhealthy"


# Schema and the fixed check set

def test_report_has_the_fixed_schema_and_one_record_per_dependency(monkeypatch, tmp_path):
    secret_host = "https://secret-host.services.ai.azure.com"
    values = {"FOUNDRY_PROJECT_ENDPOINT": secret_host}
    monkeypatch.setattr(d, "setting", lambda name, default="": values.get(name, default))
    monkeypatch.setattr(d, "speech_endpoint", lambda: "https://secret-speech.example")

    body = Diagnostics().report(tmp_path)

    assert set(body) == {"generated_at", "overall_status", "checks"}
    assert [check["id"] for check in body["checks"]] == [
        "frontend_vercel", "fastapi_backend", "azure_container_apps", "azure_container_registry",
        "docker_runtime_image_metadata", "managed_identity", "microsoft_foundry",
        "foundry_agents_model_deployment", "azure_ai_speech", "application_insights",
        "azure_files_persistence", "postgresql",
    ]
    for check in body["checks"]:
        assert set(check) == {
            "id", "status", "checked_at", "latency_ms", "description", "verification_method", "stale",
        }
        assert check["status"] in {"healthy", "degraded", "unhealthy", "unknown", "planned"}
        assert check["stale"] is False
    by_id = checks_by_id(body)
    assert by_id["postgresql"]["status"] == "planned" and by_id["postgresql"]["checked_at"] is None
    assert by_id["fastapi_backend"]["status"] == "healthy"
    assert by_id["microsoft_foundry"]["status"] == "unknown"  # configured, not contacted in routine checks
    assert by_id["frontend_vercel"]["status"] == "unknown"  # the backend never claims Vercel health
    assert body["overall_status"] == "unknown"

    text = json.dumps(body)
    assert "secret-host" not in text and "secret-speech" not in text and "services.ai" not in text


def test_missing_foundry_and_speech_configuration_is_unknown_not_a_service_claim(monkeypatch, tmp_path):
    def no_speech():
        raise d.TranscriptionError("not configured")

    monkeypatch.setattr(d, "setting", lambda name, default="": default)
    monkeypatch.setattr(d, "speech_endpoint", no_speech)
    by_id = checks_by_id(Diagnostics().report(tmp_path))
    assert (by_id["microsoft_foundry"]["status"], by_id["microsoft_foundry"]["verification_method"]) == ("unknown", "not_configured")
    assert (by_id["azure_ai_speech"]["status"], by_id["azure_ai_speech"]["verification_method"]) == ("unknown", "not_configured")


# Routine cache

def test_routine_results_are_cached_for_30_seconds(tmp_path):
    calls = []
    clock = Clock()
    service = Diagnostics(routine=((d.FASTAPI, lambda runs: calls.append(1) or ("healthy", "fake")),), deep=(), clock=clock)

    service.report(tmp_path)
    clock.now += 29
    service.report(tmp_path)
    assert len(calls) == 1
    clock.now += 2
    service.report(tmp_path)
    assert len(calls) == 2


# Deep checks: single flight, minimum interval, stale results

def test_deep_checks_are_single_flight(tmp_path):
    clock = Clock()
    holder = {}

    def reentrant(runs):
        with pytest.raises(DiagnosticsBusy):
            holder["service"].deep(runs)  # a second request while the first one runs
        return "healthy", "fake"

    service = Diagnostics(routine=(), deep=((d.IDENTITY, reentrant),), clock=clock)
    holder["service"] = service
    body = service.deep(tmp_path)
    assert checks_by_id(body)["managed_identity"]["status"] == "healthy"


def test_deep_checks_wait_60_seconds_between_starts_and_report_retry_after(tmp_path):
    clock = Clock()
    runs = []
    service = Diagnostics(routine=(), deep=((d.IDENTITY, lambda r: runs.append(1) or ("healthy", "fake")),), clock=clock)

    service.deep(tmp_path)
    clock.now += 45
    with pytest.raises(DiagnosticsRateLimited) as limited:
        service.deep(tmp_path)
    assert limited.value.retry_after == 15
    assert len(runs) == 1

    clock.now += 15
    service.deep(tmp_path)
    assert len(runs) == 2


def test_deep_results_are_kept_for_300_seconds_then_marked_stale(tmp_path):
    clock = Clock()
    service = Diagnostics(routine=((d.IDENTITY, fixed("unknown", "token_not_requested")),),
                          deep=((d.IDENTITY, fixed("healthy", "token_request")),), clock=clock)
    service.deep(tmp_path)

    fresh = checks_by_id(service.report(tmp_path))[d.IDENTITY]
    assert (fresh["status"], fresh["stale"], fresh["verification_method"]) == ("healthy", False, "token_request")

    clock.now += 301
    old = service.report(tmp_path)
    assert checks_by_id(old)[d.IDENTITY]["stale"] is True
    assert checks_by_id(old)[d.IDENTITY]["status"] == "healthy"  # kept, but flagged
    assert old["overall_status"] == "unknown"  # and never counted as current health


def test_a_probe_that_raises_is_unknown_and_leaks_nothing(tmp_path):
    def broken(runs):
        raise RuntimeError("https://secret.example token=abc123")

    service = Diagnostics(routine=((d.FASTAPI, broken),), deep=(), clock=Clock())
    body = service.report(tmp_path)
    (check,) = body["checks"]
    assert (check["status"], check["verification_method"]) == ("unknown", "check_error")
    assert "secret" not in json.dumps(body) and "abc123" not in json.dumps(body)


# Safe mocked checker behaviour

def test_azure_files_probe_is_skipped_without_a_mount(tmp_path):
    assert d._deep_files(tmp_path) == ("unknown", "no_mount_detected")
    assert list(tmp_path.iterdir()) == []


def test_azure_files_probe_writes_and_removes_its_file_inside_the_mount(monkeypatch, tmp_path):
    monkeypatch.setattr(d.os.path, "ismount", lambda path: True)
    assert d._deep_files(tmp_path) == ("healthy", "temporary_file_probe")
    assert list(tmp_path.iterdir()) == []


def test_azure_files_write_failure_is_unhealthy(monkeypatch, tmp_path):
    monkeypatch.setattr(d.os.path, "ismount", lambda path: True)
    assert d._deep_files(tmp_path / "missing") == ("unhealthy", "temporary_file_probe")
    assert not (tmp_path / "missing").exists()


def test_speech_reachability_maps_answers_without_claiming_validation(monkeypatch):
    monkeypatch.setattr(d, "speech_endpoint", lambda: "https://speech.example")
    calls = []

    class Answer:
        def __init__(self, status):
            self.status_code = status

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def answer_with(status):
        def get(url, **kwargs):
            calls.append(kwargs)
            return Answer(status)

        return get

    monkeypatch.setattr(d.requests, "get", answer_with(204))
    assert d._deep_speech(None) == ("healthy", "https_reachability_only")
    assert calls[-1]["allow_redirects"] is False and calls[-1]["timeout"] == d.SPEECH_TIMEOUT
    assert calls[-1].get("stream") is True  # no body is read
    for status in (401, 403, 404):
        monkeypatch.setattr(d.requests, "get", answer_with(status))
        assert d._deep_speech(None) == ("unknown", "https_reachability_only")
    monkeypatch.setattr(d.requests, "get", answer_with(503))
    assert d._deep_speech(None) == ("degraded", "https_reachability_only")

    def refused(url, **kwargs):
        raise requests.ConnectionError("speech.example refused")

    monkeypatch.setattr(d.requests, "get", refused)
    assert d._deep_speech(None) == ("unhealthy", "https_reachability_only")
    assert "reachability only" in d.DESCRIPTIONS[d.SPEECH]


def test_speech_without_configuration_is_unknown_and_makes_no_request(monkeypatch):
    def no_speech():
        raise d.TranscriptionError("not configured")

    monkeypatch.setattr(d, "speech_endpoint", no_speech)
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: pytest.fail("no request without configuration"))
    assert d._deep_speech(None) == ("unknown", "not_configured")


ALL_NAMES = [default for _, default in d.REQUIRED_AGENTS]


class FakePages:
    """Like azure-core's page iterator: each fetched page updates continuation_token."""

    def __init__(self, pages):
        self._pages = [list(page) for page in pages]
        self.fetched = 0
        self.continuation_token = None

    def __iter__(self):
        return self

    def __next__(self):
        if not self._pages:
            raise StopIteration
        page = self._pages.pop(0)
        self.fetched += 1
        self.continuation_token = "next" if self._pages else None
        return iter(page)


class FakeItemPaged:
    def __init__(self, pages):
        self._pages = pages

    def by_page(self):
        return self._pages

    def __iter__(self):
        for page in self._pages:
            yield from page


class FakeAgents:
    """Stands in for project.agents. Records each list call and the options it received."""

    def __init__(self, names=None, error=None, pages=None):
        if pages is None:
            names = list(names) if names is not None else ALL_NAMES
            pages = [[SimpleNamespace(name=name) for name in names]]
        self.pages = pages
        self.error = error
        self.calls = []
        self.pager = None

    def list(self, limit, **options):
        self.calls.append({"limit": limit, **options})
        if self.error:
            raise self.error
        self.pager = FakePages(self.pages)
        return FakeItemPaged(self.pager)


class FakeDeployments:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def get(self, name, **options):
        self.calls.append({"name": name, **options})
        if self.error:
            raise self.error
        return SimpleNamespace(name=name)


def http_error(status):
    error = HttpResponseError(message="refused")
    error.status_code = status
    return error


def fake_project(agents, deployments, constructed):
    class Project:
        def __init__(self, endpoint, credential, allow_preview, **options):
            constructed.append({"allow_preview": allow_preview, **options})
            self.agents = agents
            self.deployments = deployments

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return Project


class Credential:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


FOUNDRY_ENV = {
    "FOUNDRY_PROJECT_ENDPOINT": "https://project.example",
    "MODEL_DEPLOYMENT_NAME": "chat",
    "IDENTITY_ENDPOINT": "http://identity.example",
}
BOUNDED = {"connection_timeout": d.REMOTE_CONNECT_SECONDS, "read_timeout": d.REMOTE_READ_SECONDS}


def fake_identity(built):
    class Identity(Credential):
        def __init__(self, **options):
            built.append(options)

        def get_token(self, scope):
            return SimpleNamespace(token="not-logged")

    return Identity


def use_foundry(monkeypatch, agents=None, deployments=None, env=FOUNDRY_ENV):
    monkeypatch.setattr(d, "setting", lambda name, default="": env.get(name, default))
    identities = []
    monkeypatch.setattr(d, "ManagedIdentityCredential", fake_identity(identities))
    constructed = []
    agents = agents or FakeAgents()
    deployments = deployments or FakeDeployments()
    monkeypatch.setattr(d, "AIProjectClient", fake_project(agents, deployments, constructed))
    return agents, deployments, constructed


def test_foundry_reads_metadata_only_with_no_retries_and_explicit_timeouts(monkeypatch):
    agents, deployments, constructed = use_foundry(monkeypatch)

    assert d._deep_foundry(None) == ("healthy", "agent_metadata_list")
    assert d._deep_agents(None) == ("healthy", "agent_and_deployment_metadata")

    assert constructed and all(options["retry_total"] == 0 for options in constructed)
    assert all(BOUNDED.items() <= call.items() for call in agents.calls + deployments.calls)  # timeouts on every call
    assert deployments.calls == [{"name": "chat", **BOUNDED}]


def test_all_nine_required_agents_are_read_with_one_list_and_one_deployment_lookup(monkeypatch):
    agents, deployments, _ = use_foundry(monkeypatch)
    assert d._deep_agents(None) == ("healthy", "agent_and_deployment_metadata")

    expected = {"ORCHESTRATOR_AGENT_NAME": "orchestrator-agent", "MEETING_AGENT_NAME": "meeting-intelligence-agent",
                "SCOPE_AGENT_NAME": "scope-requirements-agent", "SOLUTION_ARCHITECT_AGENT_NAME": "solution-architect-agent",
                "ESTIMATION_AGENT_NAME": "estimation-agent", "RESOURCE_PLANNING_AGENT_NAME": "resource-planning-agent",
                "FINANCIAL_AGENT_NAME": "financial-agent", "RISK_QUALITY_AGENT_NAME": "risk-quality-agent",
                "PROPOSAL_AGENT_NAME": "proposal-agent"}
    assert dict(d.REQUIRED_AGENTS) == expected
    assert len(agents.calls) == 1 and agents.calls[0]["limit"] == 100
    assert len(deployments.calls) == 1


@pytest.mark.parametrize("missing", ["orchestrator-agent", "resource-planning-agent", "financial-agent", "risk-quality-agent"])
def test_a_missing_required_agent_is_unhealthy(monkeypatch, missing):
    names = [default for _, default in d.REQUIRED_AGENTS if default != missing]
    use_foundry(monkeypatch, agents=FakeAgents(names=names))
    assert d._deep_agents(None) == ("unhealthy", "required_agents_missing")


def test_a_forbidden_deployment_lookup_is_unknown_not_missing(monkeypatch):
    use_foundry(monkeypatch, deployments=FakeDeployments(error=http_error(403)))
    assert d._deep_agents(None) == ("unknown", "deployment_metadata_forbidden")


def test_a_missing_deployment_is_unhealthy(monkeypatch):
    use_foundry(monkeypatch, deployments=FakeDeployments(error=ResourceNotFoundError(message="gone")))
    assert d._deep_agents(None) == ("unhealthy", "agent_and_deployment_metadata")


def test_forbidden_agent_listing_is_unknown(monkeypatch):
    use_foundry(monkeypatch, agents=FakeAgents(error=http_error(403)))
    assert d._deep_agents(None) == ("unknown", "agent_and_deployment_metadata")


def test_a_listing_with_more_pages_cannot_prove_an_agent_is_missing(monkeypatch):
    pages = [[SimpleNamespace(name="unrelated")], [SimpleNamespace(name=name) for name in ALL_NAMES]]
    agents, _, _ = use_foundry(monkeypatch, agents=FakeAgents(pages=pages))
    assert d._deep_agents(None) == ("unknown", "agent_list_truncated")
    assert agents.pager.fetched == 1  # only one agent-list page is ever requested


def test_all_nine_on_the_first_page_are_enough_even_when_more_pages_exist(monkeypatch):
    pages = [[SimpleNamespace(name=name) for name in ALL_NAMES], [SimpleNamespace(name="other")]]
    agents, _, _ = use_foundry(monkeypatch, agents=FakeAgents(pages=pages))
    assert d._deep_agents(None) == ("healthy", "agent_and_deployment_metadata")
    assert agents.pager.fetched == 1


def test_without_an_identity_endpoint_foundry_and_agents_are_unknown_and_build_no_client(monkeypatch):
    env = {"FOUNDRY_PROJECT_ENDPOINT": "https://project.example", "MODEL_DEPLOYMENT_NAME": "chat"}
    _, _, constructed = use_foundry(monkeypatch, env=env)
    assert d._deep_foundry(None) == ("unknown", "managed_identity_not_configured")
    assert d._deep_agents(None) == ("unknown", "managed_identity_not_configured")
    assert constructed == []


def test_missing_foundry_or_deployment_configuration_makes_no_client(monkeypatch):
    _, _, constructed = use_foundry(monkeypatch, env={"FOUNDRY_PROJECT_ENDPOINT": "https://project.example"})
    assert d._deep_agents(None) == ("unknown", "not_configured")
    assert constructed == []

    _, _, constructed = use_foundry(monkeypatch, env={})
    assert d._deep_foundry(None) == ("unknown", "not_configured")
    assert constructed == []


def test_identity_uses_only_the_managed_identity_when_its_endpoint_is_present(monkeypatch):
    from scopepilot import credentials

    def forbidden(*args, **kwargs):
        pytest.fail("no CLI or developer login may be used by the identity check")

    built, scopes = [], []

    class ManagedIdentity(Credential):
        def __init__(self, **options):
            built.append(options)

        def get_token(self, scope):
            scopes.append(scope)
            return SimpleNamespace(token="not-logged")

    monkeypatch.setattr(d, "setting", lambda name, default="": {"IDENTITY_ENDPOINT": "http://identity.example"}.get(name, default))
    monkeypatch.setattr(d, "ManagedIdentityCredential", ManagedIdentity)
    monkeypatch.setattr(credentials, "AzureCliCredential", forbidden)  # never constructed by any check

    assert d._deep_identity(None) == ("healthy", "token_request")
    assert built == [{"retry_total": 0, "connection_timeout": d.REMOTE_CONNECT_SECONDS, "read_timeout": d.REMOTE_READ_SECONDS}]
    assert scopes == [d.FOUNDRY_SCOPE]


def test_identity_without_its_endpoint_is_unknown_and_builds_no_credential(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("no credential may be built without IDENTITY_ENDPOINT")

    monkeypatch.setattr(d, "setting", lambda name, default="": default)
    monkeypatch.setattr(d, "ManagedIdentityCredential", forbidden)
    assert d._deep_identity(None) == ("unknown", "managed_identity_not_configured")


def test_identity_without_a_token_is_unhealthy(monkeypatch):
    class Refused(Credential):
        def __init__(self, **options):
            pass

        def get_token(self, scope):
            raise CredentialUnavailableError(message="no identity")

    monkeypatch.setattr(d, "setting", lambda name, default="": {"IDENTITY_ENDPOINT": "http://identity.example"}.get(name, default))
    monkeypatch.setattr(d, "ManagedIdentityCredential", Refused)
    assert d._deep_identity(None) == ("unhealthy", "token_request")


def test_deep_run_executes_only_the_fixed_probes(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(d, "DEEP_PROBES", ((d.IDENTITY, lambda runs: seen.append(d.IDENTITY) or ("healthy", "token_request")),))
    service = Diagnostics(routine=(), deep=d.DEEP_PROBES, clock=Clock())
    assert checks_by_id(service.deep(tmp_path))[d.IDENTITY]["status"] == "healthy"
    assert seen == [d.IDENTITY]


def test_independent_probes_run_at_the_same_time(tmp_path):
    # A barrier of the full size only opens if every probe is running at once. Run one after
    # another, the first would wait out the barrier and the probes would come back unknown.
    barrier = threading.Barrier(len(d.DEEP_PROBES))

    def together(runs):
        barrier.wait(timeout=2)
        return "healthy", "fake"

    probes = tuple((check_id, together) for check_id, _ in d.DEEP_PROBES)
    service = Diagnostics(routine=(), deep=probes, clock=Clock())
    body = service.deep(tmp_path)
    assert [check["status"] for check in body["checks"]] == ["healthy"] * len(d.DEEP_PROBES)


def test_a_probe_still_blocked_at_the_deadline_is_unknown_and_holds_the_gate_until_it_returns(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "DEEP_DEADLINE_SECONDS", 0.05)
    release, returned = threading.Event(), threading.Event()

    def stuck(runs):
        release.wait(5)  # stands in for a hung mount that Python cannot interrupt
        returned.set()
        return "healthy", "fake"

    service = Diagnostics(routine=(), deep=((d.FILES, stuck),), clock=Clock())
    body = service.deep(tmp_path)
    (check,) = body["checks"]
    assert (check["status"], check["verification_method"]) == ("unknown", "deadline_exceeded")

    with pytest.raises(DiagnosticsBusy):  # no second run may stack on the blocked one
        service.deep(tmp_path)

    release.set()
    assert returned.wait(5)
    opened = time.monotonic() + 2
    while True:  # the gate reopens once the probe has really returned
        try:
            service.deep(tmp_path)
        except DiagnosticsBusy:
            assert time.monotonic() < opened, "the gate never reopened"
            time.sleep(0.01)
        except DiagnosticsRateLimited:
            break  # gate open; the 60 s minimum interval is what stops it now


def test_timeouts_bound_every_remote_call_and_the_deadline_is_under_ten_seconds():
    per_call = d.REMOTE_CONNECT_SECONDS + d.REMOTE_READ_SECONDS
    assert d.SPEECH_TIMEOUT == (d.REMOTE_CONNECT_SECONDS, d.REMOTE_READ_SECONDS)
    assert d.DEEP_DEADLINE_SECONDS == 8.0 and d.DEEP_DEADLINE_SECONDS < 10
    # Foundry: token request, then one list call. Fits within the deadline.
    assert 2 * per_call <= d.DEEP_DEADLINE_SECONDS
    # Agents: token, one list page and one deployment lookup can add up to 3 * per_call (9 s). If all
    # three time out, the deadline reports that probe as unknown / deadline_exceeded. Nothing is guessed.
    assert 3 * per_call > d.DEEP_DEADLINE_SECONDS
    assert len(d.DEEP_PROBES) <= d.DEEP_WORKERS
    assert d.REMOTE_CONNECT_SECONDS <= 2 and d.REMOTE_READ_SECONDS <= 2
    assert d.AGENT_PAGE_SIZE == 100

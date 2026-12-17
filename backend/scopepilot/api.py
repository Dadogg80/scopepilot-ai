"""API on top of the chain and the approval step (ADR-062, ADR-068).

State is files under runs/ (ADR-055), or under RUNS_DIR (ADR-080). Every route except /health needs the
header X-API-Key, which must match SCOPEPILOT_API_KEY. If the key is not set,
every protected route refuses the request (fail closed). Requests for other
hosts (ALLOWED_HOSTS) or from other web origins (ALLOWED_ORIGINS) are refused.

Local, with the key set in .env:

    uvicorn scopepilot.api:app --app-dir backend --host 127.0.0.1 --port 8000

In Azure Container Apps the same command runs with --host 0.0.0.0 (see Dockerfile).
"""

from __future__ import annotations

import ast
import fcntl
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import tempfile
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, FastAPI, File, Form, Header, HTTPException, Request, Security, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import approvals, clarifications, company_pricing, diagnostics, drafts, outbound, progress, resource_costs, setup_resource_store, telemetry
from .agents.foundry_client import describe_error
from .agents.setup_cost_chat import SetupQuestionInvalid, SetupQuestionUnavailable, explain_setup_question
from .agents.setup_preview import SetupPreviewBusy, SetupPreviewUnavailable, get_setup_smoke_preview
from .agents.proposal_discussion import DiscussionUnavailable, discuss_proposal
from .config import setting
from . import recording_store
from .contract import create_contract, has_contract, read_contract
from .orchestrator import run_chain
from .pricing_tool import MARKETS
from .proposal import build_dto, check_draft, draft_from_public_basis, render
from .proposal_revision import correction_preview, implementation_checklist
from .transcription import as_text, transcribe

# RUNS_DIR points at a mounted volume (Azure Files) in Container Apps; locally it is runs/.
RUNS = Path(os.environ.get("RUNS_DIR") or Path(__file__).resolve().parents[2] / "runs")


def _list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


ORIGINS = _list(setting("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"))
HOSTS = _list(setting("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver"))
API_KEY = setting("SCOPEPILOT_API_KEY")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "testserver"}


def docs_enabled(flag: str, hosts: list[str]) -> bool:
    """Swagger is a local development aid: it needs API_DOCS=1 and no host other than a local one."""
    return flag == "1" and set(hosts) <= LOCAL_HOSTS


DOCS = docs_enabled(setting("API_DOCS"), HOSTS)


def _state_file(run_id: str) -> Path:
    try:
        return RUNS / "api" / f"{UUID(run_id)}.json"
    except ValueError:
        raise HTTPException(404, "Unknown run") from None


def _run_state_in_database() -> bool:
    """Run state in PostgreSQL when RUN_STATE_BACKEND=postgres. Files remain the default."""
    return os.environ.get("RUN_STATE_BACKEND", "").strip().lower() == "postgres"


def _save(state: dict) -> None:
    if _run_state_in_database():
        from . import database, pg_documents

        connection = database.connect()
        try:
            pg_documents.upsert(connection, "runs", state["id"], state)
        finally:
            connection.close()
        return
    path = _state_file(state["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _all_states() -> list[dict]:
    """Every saved run state, from PostgreSQL or from the files in the api folder."""
    if _run_state_in_database():
        from . import database, pg_documents

        connection = database.connect()
        try:
            keys = pg_documents.keys(connection, "runs")
            rows = [pg_documents.get(connection, "runs", key) for key in keys]
        finally:
            connection.close()
        return [row[1] for row in rows if row]
    return [json.loads(path.read_text(encoding="utf-8")) for path in (RUNS / "api").glob("*.json")]


def _lineage_lock(lineage_id: str) -> Path:
    return RUNS / "api" / "lineages" / f"{UUID(lineage_id)}.lock"


def _try_acquire_file_lock(path: Path) -> int | None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(descriptor)
        return None
    except Exception:
        os.close(descriptor)
        raise
    return descriptor


def _acquire_lineage(lineage_id: str) -> int:
    path = _lineage_lock(lineage_id)
    descriptor = _try_acquire_file_lock(path)
    if descriptor is None:
        raise HTTPException(409, "A run is already queued or running for this lineage") from None
    return descriptor


def _release_file_lock(descriptor: int) -> None:
    try:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


@contextmanager
def _submission_key_lock(key_hash: str):
    path = RUNS / "api" / "idempotency" / f"{key_hash}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    locked = False
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        locked = True
        yield
    finally:
        try:
            if locked:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _validate_idempotency_key(value: str | None, operation: str) -> str | None:
    if value is None:
        return None
    try:
        canonical = str(UUID(value))
    except (ValueError, AttributeError):
        raise HTTPException(400, "Idempotency-Key must be a lowercase UUID") from None
    if canonical != value:
        raise HTTPException(400, "Idempotency-Key must be a lowercase UUID")
    return hashlib.sha256(f"{operation}:{value}".encode("ascii")).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _submission_fingerprint(
    transcript: str,
    audio_sha256: str | None,
    options: dict,
    *,
    operation: str,
    source_run_id: str | None = None,
    clarification_answers: list[dict] | None = None,
    clarification_reopenings: list[dict] | None = None,
    clarification_deferrals: list[dict] | None = None,
) -> str:
    basis = {
        "operation": operation,
        "source_run_id": source_run_id,
        "transcript": transcript,
        "audio_sha256": audio_sha256,
        "customer_name": options["customer_name"],
        "project_name": options["project_name"],
        "market": options["market"],
        "start_date": options["start_date"] and options["start_date"].isoformat(),
    }
    if clarification_answers or clarification_reopenings or clarification_deferrals:
        basis["clarification_answers"] = sorted(
            (
                {
                    "clarification_id": item["clarification_id"],
                    "answer": item["answer"].strip(),
                    "complete": item.get("complete", False),
                }
                for item in clarification_answers or []
            ),
            key=lambda item: item["clarification_id"],
        )
        basis["clarification_reopenings"] = sorted(
            (
                {"clarification_id": item["clarification_id"], "reason": item["reason"].strip()}
                for item in clarification_reopenings or []
            ),
            key=lambda item: item["clarification_id"],
        )
        basis["clarification_deferrals"] = sorted(
            (
                {"clarification_id": item["clarification_id"], "reason": item["reason"].strip()}
                for item in clarification_deferrals or []
            ),
            key=lambda item: item["clarification_id"],
        )
    encoded = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _find_idempotent_run(key_hash: str) -> dict | None:
    for state in _all_states():
        if state.get("idempotency_key_hash") == key_hash:
            return state
    return None


def _submission_response(state: dict) -> dict:
    if "submission_response" in state:
        return dict(state["submission_response"])
    return {
        "run_id": state["id"],
        "lineage_id": state.get("lineage_id") or state["id"],
        "parent_run_id": state.get("parent_run_id"),
        "supersedes_run_id": state.get("supersedes_run_id"),
    }


def _exact_transcript_occurrences(transcript: str, phrase: str) -> list[dict]:
    if not phrase:
        return []
    offsets = [0]
    for character in transcript:
        offsets.append(offsets[-1] + (2 if ord(character) > 0xFFFF else 1))

    occurrences = []
    start = 0
    pattern = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)")
    while match := pattern.search(transcript, start):
        index, end = match.span()
        occurrences.append(
            {
                "start_utf16": offsets[index],
                "end_utf16": offsets[end],
                "text": transcript[index:end],
            }
        )
        start = index + 1
    return occurrences


def _proposal_transcript_issues(result: dict, transcript: str) -> list[dict]:
    """Expose only exact validator phrases that also occur in the stored transcript."""
    proposal = result.get("proposal") or {}
    if proposal.get("status") != "blocked":
        return []

    issues = []
    prefix = "forbidden wording: "
    seen_phrases = set()
    for problem in proposal.get("problems", []):
        if not isinstance(problem, str) or not problem.startswith(prefix):
            continue
        try:
            phrase = ast.literal_eval(problem[len(prefix) :])
        except (ValueError, SyntaxError):
            continue
        if not isinstance(phrase, str):
            continue
        if phrase in seen_phrases:
            continue
        seen_phrases.add(phrase)
        occurrences = _exact_transcript_occurrences(transcript, phrase)
        if occurrences:
            issues.append(
                {
                    "code": "proposal_wording_match",
                    "source": "Proposal",
                    "message": (
                        "This exact phrase also appears in the transcript. It is a possible textual location, "
                        "not evidence that the transcript caused the proposal check to fail."
                    ),
                    "occurrences": occurrences,
                }
            )
    return issues


def _load(run_id: str) -> dict:
    if _run_state_in_database():
        from . import database, pg_documents

        connection = database.connect()
        try:
            row = pg_documents.get(connection, "runs", run_id)
        except ValueError:
            row = None
        finally:
            connection.close()
        if row is None:
            raise HTTPException(404, "Unknown run")
        return row[1]
    path = _state_file(run_id)
    if not path.exists():
        raise HTTPException(404, "Unknown run")
    return json.loads(path.read_text(encoding="utf-8"))


def _lineage_states(lineage_id: str) -> list[dict]:
    states = []
    for state in _all_states():
        if (state.get("lineage_id") or state["id"]) == lineage_id:
            states.append(state)
    return sorted(states, key=lambda item: (item.get("lineage_sequence", 0), item["created_at"]))


def _revision_context(
    lineage_id: str,
    parent_run_id: str | None,
    clarifications: list[dict],
    submitted_answers: list[dict],
) -> dict:
    if not parent_run_id:
        return {}
    by_id = {item["id"]: item for item in _lineage_states(lineage_id)}
    history = []
    seen = set()
    current_id = parent_run_id
    while current_id in by_id and current_id not in seen:
        seen.add(current_id)
        ancestor = by_id[current_id]
        history.append(ancestor)
        current_id = ancestor.get("parent_run_id")
    history.reverse()
    completed = [item for item in history if isinstance(item.get("result"), dict)]
    if not completed:
        original = history[0] if history else {}
        return {
            "schema_version": 1,
            "original_meeting_information": {},
            "original_transcript": (original.get("input") or {}).get("transcript", ""),
            "previous_customer_questions_and_answers": clarifications,
            "submitted_customer_answers": submitted_answers,
            "confirmed_requirements": [],
            "previous_scope_interpretation": {},
            "previous_decisions": [],
            "accepted_assumptions": [],
            "previous_assumptions": [],
            "unresolved_material_questions": [
                item for item in clarifications
                if item.get("materiality") == "material" and item.get("status") in ("open", "reopened", "deferred")
            ],
            "relevant_scope_changes": submitted_answers,
            "previous_proposal_approved": False,
        }

    original = history[0] if history else {}
    original_meeting = (completed[0]["result"].get("meeting_intelligence") or {})
    latest = completed[-1]
    latest_result = latest["result"]
    previous_scope = latest_result.get("scope_requirements") or {}
    decisions = []
    seen_decisions = set()
    for item in completed:
        meeting = item["result"].get("meeting_intelligence") or {}
        for decision in meeting.get("decisions", []):
            key = (decision.get("id"), decision.get("text"))
            if key not in seen_decisions:
                decisions.append(decision)
                seen_decisions.add(key)

    approved = False
    try:
        approved = approvals.find_request(_approvals_store(), latest["id"])["status"] == "approved"
    except approvals.ApprovalError:
        pass
    prior_requirements = previous_scope.get("functional_requirements", []) + previous_scope.get(
        "non_functional_requirements", []
    )
    return {
        "schema_version": 1,
        "original_meeting_information": original_meeting,
        "original_transcript": (original.get("input") or {}).get("transcript", ""),
        "previous_customer_questions_and_answers": clarifications,
        "submitted_customer_answers": submitted_answers,
        "confirmed_requirements": prior_requirements if approved else [],
        "previous_scope_interpretation": previous_scope,
        "previous_decisions": decisions,
        "accepted_assumptions": previous_scope.get("assumptions", []) if approved else [],
        "previous_assumptions": previous_scope.get("assumptions", []),
        "unresolved_material_questions": [
            item
            for item in clarifications
            if item.get("materiality") == "material" and item.get("status") in ("open", "reopened", "deferred")
        ],
        "relevant_scope_changes": submitted_answers,
        "previous_proposal_approved": approved,
    }


def _clarification_questions(result: dict) -> list[dict]:
    questions = []
    for origin, key in (
        ("meeting", "meeting_intelligence"),
        ("scope", "scope_requirements"),
    ):
        output = result.get(key) or {}
        for item in output.get("open_questions", []):
            questions.append({"origin": origin, **item})
    return questions


def _clarifications_for_state(state: dict) -> list[dict]:
    records = state.get("clarifications")
    if records is not None:
        return records
    result = state.get("result")
    if not isinstance(result, dict):
        return []
    return clarifications.reconcile_revision(
        state.get("lineage_id") or state["id"],
        state["id"],
        max(0, state.get("lineage_sequence", 1) - 1),
        [],
        [],
        _clarification_questions(result),
        at=datetime.fromisoformat(state["created_at"]),
    )[0]


def _execute(state: dict, transcript: str, audio: Path | None, options: dict, lineage_lock_fd: int) -> None:
    try:
        options = dict(options)
        submitted_answers = options.pop("clarification_answers", [])
        reopenings = options.pop("clarification_reopenings", [])
        deferrals = options.pop("clarification_deferrals", [])
        scope_change = options.pop("scope_change", None)
        parent_run_id = state.get("parent_run_id")
        parent_state = _load(parent_run_id) if parent_run_id else None
        prior_records = _clarifications_for_state(parent_state) if parent_state else []
        revision = max(0, state.get("lineage_sequence", 1) - 1)
        revision_at = datetime.now(timezone.utc)
        context_records = prior_records
        if parent_state:
            for deferral in deferrals:
                context_records = clarifications.transition(
                    context_records,
                    deferral["clarification_id"],
                    "deferred",
                    reason=deferral["reason"].strip(),
                    at=revision_at,
                    run_id=state["id"],
                    revision=revision,
                    actor="Owner",
                )
            for reopening in reopenings:
                context_records = clarifications.transition(
                    context_records,
                    reopening["clarification_id"],
                    "reopened",
                    reason=reopening["reason"].strip(),
                    evidence=reopening.get("evidence"),
                    blocking=reopening.get("blocking"),
                    at=revision_at,
                    run_id=state["id"],
                    revision=revision,
                    actor="Owner",
                )
            for answer in submitted_answers:
                context_records = clarifications.add_answer(
                    context_records,
                    answer["clarification_id"],
                    answer["answer"],
                    complete=answer.get("complete", False),
                    at=revision_at,
                    run_id=state["id"],
                    revision=revision,
                )
        state["clarifications"] = context_records
        state["clarification_progress"] = (parent_state or {}).get("clarification_progress")
        _save(state)
    except Exception as error:
        state.update(status="failed", error=describe_error(error))
        try:
            if audio:
                shutil.rmtree(audio.parent, ignore_errors=True)
            _save(state)
        finally:
            _release_file_lock(lineage_lock_fd)
        return

    def follow(record: dict) -> None:
        state["steps"] = [s for s in state["steps"] if s["name"] != record["name"]] + [record]
        _save(state)

    try:
        state["status"] = "running"
        _save(state)
        with progress.listen(follow):
            if audio:
                with progress.step("transcription"):
                    transcript = as_text(transcribe(audio))
                state["input"]["transcript"] = transcript  # so that a retry can reuse it
            customer, project = options["customer_name"], options["project_name"]
            revision_context = _revision_context(
                state["lineage_id"],
                parent_run_id,
                context_records,
                submitted_answers,
            )
            if (
                parent_state
                and submitted_answers
                and not scope_change
                and transcript == (parent_state.get("input") or {}).get("transcript")
            ):
                revision_context["clarification_only_revision"] = True
            previous_result = (parent_state or {}).get("result") or {}
            if scope_change:
                baseline = _load(scope_change["base_run_id"])
                saved = baseline["result"]
                revision_context.update(
                    owner_confirmed_addition=scope_change["requirement"],
                    confirmed_requirements=[
                        row for field in ("functional_requirements", "non_functional_requirements")
                        for row in saved["scope_requirements"].get(field, [])
                    ],
                )
                options["baseline_meeting"] = {
                    "output": saved["meeting_intelligence"],
                    "fingerprint": saved["agent_input_fingerprints"]["meeting_intelligence"],
                }
            checkpoint_connection, checkpoint_store = _run_checkpoint_store(state["id"])
            try:
                result = run_chain(
                transcript,
                run_id=state["id"],
                proposal_version=approvals.next_version(_approvals_store(), state["lineage_id"]),
                revision_context=revision_context,
                previous_result=previous_result,
                previous_fingerprints=previous_result.get("agent_input_fingerprints", {}),
                checkpoint_store=checkpoint_store,
                **options,
                )
            finally:
                if checkpoint_connection is not None:
                    checkpoint_connection.close()
        with telemetry.span("clarification.reconcile", {"run.id": state["id"]}) as current:
            questions = _clarification_questions(result)
            records, report = clarifications.reconcile_revision(
                state["lineage_id"],
                state["id"],
                revision,
                context_records,
                [],
                questions,
                at=revision_at,
            )
            submitted_complete = {
                item["clarification_id"] for item in submitted_answers if item.get("complete") is True
            }
            eligible = submitted_complete | set(result.get("verified_volume_answer_ids", []))
            for record_id in sorted(eligible - set(result.get("unapplied_clarification_ids", []))):
                record = next((item for item in records if item["id"] == record_id), None)
                if record and record["status"] == "answered":
                    emitted = any(source.get("run_id") == state["id"] for source in record["sources"])
                    reason = (
                        "A complete customer answer was received and the repeated question added no new "
                        "evidence or changed blocking assessment."
                        if emitted
                        else (
                            "A complete customer answer was received; neither clarification agent "
                            "re-raised it in this revision."
                        )
                    )
                    records = clarifications.transition(
                        records,
                        record_id,
                        "resolved",
                        reason=reason,
                        at=revision_at,
                        run_id=state["id"],
                        revision=revision,
                        actor="System",
                    )
                    report["counts"]["resolved"] += 1
            progress_report = clarifications.progress(prior_records, records)
            previous_stalls = (parent_state or {}).get("clarification_progress") or {}
            stalled_rounds = previous_stalls.get("stalled_rounds", 0) + 1 if progress_report["stalled"] else 0
            clarification_progress = {
                "round": revision,
                "new_questions": report["counts"]["new"],
                "repeated_questions": report["counts"]["repeated"],
                "resolved_questions": report["counts"]["resolved"],
                "unresolved_material": progress_report["unresolved_material"],
                "meaningful_progress": progress_report["meaningful_progress"],
                "stalled": progress_report["stalled"],
                "stalled_rounds": stalled_rounds,
                "escalate_to_owner": stalled_rounds >= 2,
            }
            current.set_attribute("clarification.round", revision)
            current.set_attribute("clarification.new", clarification_progress["new_questions"])
            current.set_attribute("clarification.repeated", clarification_progress["repeated_questions"])
            current.set_attribute("clarification.resolved", clarification_progress["resolved_questions"])
            current.set_attribute("clarification.stalled", clarification_progress["stalled"])
        if issues := _proposal_transcript_issues(result, state["input"].get("transcript", transcript)):
            result["blocking_issues"] = issues
        if scope_change:
            def comparison(output: dict) -> dict:
                totals = output.get("estimation", {}).get("totals", {})
                pricing = output.get("financial", {}).get("pricing", {})
                timeline = (output.get("resource_plan") or {}).get("timeline") or {}
                hours = [totals.get(key) for key in ("new_build_hours", "reuse_hours")]
                return {
                    "hours": sum(hours) if all(isinstance(h, (int, float)) for h in hours) else None,
                    "price": pricing.get("total_price"), "currency": pricing.get("currency"),
                    "delivery": timeline.get("end_date"),
                }
            result["scope_revision"] = {
                "base_run_id": scope_change["base_run_id"], "requirement": scope_change["requirement"],
                "before": comparison(saved), "after": comparison(result),
            }
        state["result"] = result
        state["clarifications"] = records
        state["clarification_progress"] = clarification_progress
        state["execution_metrics"] = result.get("execution_metrics", {"executed": 0, "reused": 0})
        state["executed_agents"] = result.get("executed_agents", [])
        state["reused_agents"] = result.get("reused_agents", [])
        _save(state)
        if result.get("proposal", {}).get("status") == "draft":
            request = approvals.create_request(
                _approvals_store(),
                {
                    **result,
                    "lineage_id": state["lineage_id"],
                    "lineage_sequence": state["lineage_sequence"],
                    "parent_run_id": state["parent_run_id"],
                },
            )
            state["supersedes_run_id"] = request["supersedes_run_id"]
        state.update(status=result["status"], result=result)
    except Exception as error:
        message = str(error) if isinstance(error, company_pricing.CompanyPricingUnavailable) else describe_error(error)
        state.update(status="failed", error=message)
    finally:
        try:
            if audio:
                shutil.rmtree(audio.parent, ignore_errors=True)
            _save(state)
        finally:
            _release_file_lock(lineage_lock_fd)

def _approvals_store():
    """Approval records on disk by default; PostgreSQL when APPROVALS_BACKEND=postgres."""
    from .pg_approval_store import PgRequestStore

    if os.environ.get("APPROVALS_BACKEND", "").strip().lower() == "postgres":
        return PgRequestStore(RUNS / "approvals")
    return RUNS / "approvals"



def _run_checkpoint_store(run_id: str):
    """Off by default. RUN_CHECKPOINT_BACKEND=postgres stores committed agent outputs in PostgreSQL."""
    if os.environ.get("RUN_CHECKPOINT_BACKEND", "").strip().lower() != "postgres":
        return None, None
    from . import database, pg_checkpoints

    connection = database.connect()
    return connection, pg_checkpoints.RunCheckpoints(connection, run_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    telemetry.configure()
    if os.environ.get("POSTGRES_MIGRATE_ON_STARTUP", "").lower() == "true":
        # Idempotent: migrations already recorded in schema_migrations are skipped.
        from . import database

        connection = database.connect()
        try:
            applied = database.migrate(connection)
        finally:
            connection.close()
        logging.getLogger(__name__).info("Applied %d PostgreSQL migration(s)", len(applied))
    # Only recover runs whose lineage lock is not held by another live worker.
    for state in _all_states():
        has_result = isinstance(state.get("result"), dict)
        if state["status"] in ("queued", "running") or (state["status"] == "failed" and has_result):
            lineage_id = state.get("lineage_id") or state["id"]
            try:
                lock_fd = _try_acquire_file_lock(_lineage_lock(lineage_id))
            except ValueError:
                continue
            if lock_fd is None:
                continue
            try:
                latest = _load(state["id"])
                latest_has_result = isinstance(latest.get("result"), dict)
                recoverable = latest["status"] in ("queued", "running") or (
                    latest["status"] == "failed" and latest_has_result
                )
                if recoverable:
                    result = latest.get("result")
                    if not isinstance(result, dict):
                        _save(
                            {
                                **latest,
                                "status": "failed",
                                "error": "The server stopped during the run",
                            }
                        )
                        continue

                    proposal = result.get("proposal") or {}
                    recovered_status = result.get("status", "failed")
                    updates = {"status": recovered_status, "error": None}
                    if proposal.get("status") == "draft":
                        request = approvals.ensure_request(
                            _approvals_store(),
                            {
                                **result,
                                "lineage_id": latest.get("lineage_id") or latest["id"],
                                "lineage_sequence": latest.get("lineage_sequence", 0),
                                "parent_run_id": latest.get("parent_run_id"),
                            },
                        )
                        updates.update(status=request["status"], supersedes_run_id=request.get("supersedes_run_id"))
                    _save({**latest, **updates})
            finally:
                _release_file_lock(lock_fd)
    approvals.reconcile_all_lineages(_approvals_store())
    yield
    telemetry.flush()


# With a key set (Azure), the interactive API docs are off: they would show the API to anyone.
# API_DOCS=1 turns them on for local development only. Calls from the page still need the key (Authorize).
app = FastAPI(
    title="ScopePilot AI",
    lifespan=lifespan,
    docs_url="/docs" if DOCS or not API_KEY else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS or not API_KEY else None,
    dependencies=[Security(APIKeyHeader(name="X-API-Key", auto_error=False))] if DOCS else [],
)


@app.middleware("http")
async def require_api_key(request: Request, call_next):
    docs_page = DOCS and request.url.path.rstrip("/") in ("/docs", "/openapi.json")
    if request.url.path in ("/health", "/health/database") or request.method == "OPTIONS" or docs_page:
        return await call_next(request)
    if not API_KEY:
        return JSONResponse({"detail": "Server has no API key configured"}, status_code=503)
    given = request.headers.get("x-api-key", "")
    if not secrets.compare_digest(given.encode(), API_KEY.encode()):
        return JSONResponse({"detail": "Invalid or missing API key"}, status_code=401)
    return await call_next(request)


@app.middleware("http")
async def only_known_origins(request: Request, call_next):
    origin = request.headers.get("origin")
    own = f"{request.url.scheme}://{request.url.netloc}"
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin not in [*ORIGINS, own]:
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-API-Key"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/database")
def database_health() -> dict:
    """Read-only: which schema migrations the database records as applied. Names only, no connection details."""
    from . import database

    if not os.environ.get("POSTGRES_HOST"):
        return {"configured": False, "migrations": []}
    connection = database.connect()
    try:
        return {"configured": True, "migrations": database.applied_migrations(connection)}
    finally:
        connection.close()


@app.post("/setup/company-pricing/test")
def test_company_pricing_setup() -> dict:
    """Use only a fixed synthetic scenario; do not read or save workspace pricing."""
    try:
        return get_setup_smoke_preview()
    except SetupPreviewBusy:
        raise HTTPException(429, "A Setup test just ran or is still running. Try again shortly.") from None
    except SetupPreviewUnavailable as error:
        raise HTTPException(503, str(error)) from None


@app.post("/setup/resource-cost/preview")
async def preview_setup_resource_cost(request: Request) -> JSONResponse:
    """Calculate one resource's preview without logging or persisting the amounts."""
    headers = {"Cache-Control": "no-store"}
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            return JSONResponse({"detail": "Cost preview request is too large."}, status_code=413, headers=headers)
        body.extend(chunk)
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return JSONResponse({"detail": "Expected a valid JSON cost request."}, status_code=422, headers=headers)
    try:
        result = resource_costs.preview_resource_cost(payload)
    except resource_costs.ResourceCostInputError as error:
        return JSONResponse({"detail": str(error)}, status_code=422, headers=headers)
    return JSONResponse(result, headers=headers)


@app.post("/setup/resource-cost/question")
async def discuss_setup_cost_question(request: Request) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 2048:
            return JSONResponse({"detail": "Setup question is too large."}, status_code=413, headers=headers)
        body.extend(chunk)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return JSONResponse({"detail": "Expected a JSON Setup question."}, status_code=422, headers=headers)
    try:
        reply = await run_in_threadpool(explain_setup_question, data)
    except SetupQuestionInvalid as error:
        return JSONResponse({"detail": str(error)}, status_code=422, headers=headers)
    except SetupQuestionUnavailable as error:
        return JSONResponse({"detail": str(error)}, status_code=503, headers=headers)
    return JSONResponse({"reply": reply}, headers=headers)


async def _setup_resource_request(request: Request, *, approval: bool) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if setting("SETUP_COST_SAVE") != "1":
        return JSONResponse({"detail": "Setup saving is disabled."}, status_code=404, headers=headers)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 32768:
            return JSONResponse({"detail": "The Setup batch is too large."}, status_code=413, headers=headers)
        body.extend(chunk)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return JSONResponse({"detail": "Expected a JSON Setup batch."}, status_code=422, headers=headers)
    try:
        operation = setup_resource_store.save_batch if approval else setup_resource_store.prepare_batch
        result = await run_in_threadpool(operation, data, API_KEY)
    except setup_resource_store.ResourceSetupInvalid as error:
        return JSONResponse({"detail": str(error)}, status_code=422, headers=headers)
    except setup_resource_store.ResourceSetupConflict as error:
        return JSONResponse({"detail": str(error)}, status_code=409, headers=headers)
    except setup_resource_store.ResourceSetupUnavailable as error:
        return JSONResponse({"detail": str(error)}, status_code=503, headers=headers)
    return JSONResponse(result, headers=headers)


@app.post("/setup/resources/review")
async def review_setup_resources(request: Request) -> JSONResponse:
    return await _setup_resource_request(request, approval=False)


@app.post("/setup/resources/approve")
async def approve_setup_resources(request: Request) -> JSONResponse:
    return await _setup_resource_request(request, approval=True)


@app.get("/setup/resources")
def list_setup_resources() -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if setting("SETUP_COST_SAVE") != "1":
        return JSONResponse({"detail": "Setup saving is disabled."}, status_code=404, headers=headers)
    try:
        return JSONResponse(setup_resource_store.saved_resources(), headers=headers)
    except setup_resource_store.ResourceSetupUnavailable as error:
        return JSONResponse({"detail": str(error)}, status_code=503, headers=headers)


@app.get("/diagnostics")
def get_diagnostics() -> dict:
    """Local checks only, cached for 30 seconds. Remote dependencies show unknown until a deep check."""
    return diagnostics.service.report(RUNS)


@app.post("/diagnostics/deep")
def run_deep_diagnostics() -> dict:
    """Fixed, bounded, read-only checks. No input, no LLM or transcription calls. One at a time, 60 s apart."""
    try:
        return diagnostics.service.deep(RUNS)
    except diagnostics.DiagnosticsBusy:
        raise HTTPException(409, "A deep check is already running.") from None
    except diagnostics.DiagnosticsRateLimited as limited:
        raise HTTPException(
            429, "Wait before starting another deep check.", headers={"Retry-After": str(limited.retry_after)}
        ) from None


@app.post("/runs", status_code=202)
def start_run(
    background: BackgroundTasks,
    transcript: str = Form(""),
    audio: UploadFile | None = File(None),
    customer_name: str = Form(""),
    project_name: str = Form(""),
    market: str = Form("ES-IT"),
    start_date: date | None = Form(None),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict:
    key_hash = _validate_idempotency_key(idempotency_key, "create")
    if bool(transcript.strip()) == bool(audio):
        raise HTTPException(422, "Send either a transcript or an audio file")
    if market not in MARKETS:
        raise HTTPException(422, f"market must be one of {', '.join(MARKETS)}")
    saved = None
    try:
        audio_sha256 = None
        if audio:
            saved = Path(tempfile.mkdtemp()) / f"audio{Path(audio.filename or '').suffix[:8]}"
            with saved.open("wb") as target:
                shutil.copyfileobj(audio.file, target)
            audio_sha256 = _file_sha256(saved)

        options = {
            "market": market,
            "start_date": start_date,
            "customer_name": customer_name.strip(),
            "project_name": project_name.strip(),
        }
        fingerprint = (
            _submission_fingerprint(transcript, audio_sha256, options, operation="create") if key_hash else None
        )
        return _queue(
            background,
            transcript,
            saved,
            options,
            idempotency_key_hash=key_hash,
            submission_fingerprint=fingerprint,
        )
    except Exception:
        if saved:
            shutil.rmtree(saved.parent, ignore_errors=True)
        raise


def _queue(
    background: BackgroundTasks,
    transcript: str,
    audio: Path | None,
    options: dict,
    *,
    idempotency_key_hash: str | None = None,
    submission_fingerprint: str | None = None,
) -> dict:
    if not idempotency_key_hash:
        return _queue_new(background, transcript, audio, options)

    with _submission_key_lock(idempotency_key_hash):
        existing = _find_idempotent_run(idempotency_key_hash)
        if existing:
            if existing.get("submission_fingerprint") != submission_fingerprint:
                raise HTTPException(409, "Idempotency key was already used with a different submission")
            if audio:
                shutil.rmtree(audio.parent, ignore_errors=True)
            return _submission_response(existing)
        return _queue_new(
            background,
            transcript,
            audio,
            options,
            idempotency_key_hash=idempotency_key_hash,
            submission_fingerprint=submission_fingerprint,
        )


def _queue_new(
    background: BackgroundTasks,
    transcript: str,
    audio: Path | None,
    options: dict,
    *,
    idempotency_key_hash: str | None = None,
    submission_fingerprint: str | None = None,
) -> dict:
    start = options["start_date"]
    run_id = str(uuid4())
    lineage_id = options.pop("lineage_id", None) or run_id
    parent_run_id = options.pop("parent_run_id", None)
    if not parent_run_id:
        try:
            reference = company_pricing.active_reference(options["market"])
        except company_pricing.CompanyPricingUnavailable as error:
            raise HTTPException(503, str(error)) from None
        if reference:
            options["company_pricing_reference"] = reference
    lineage_lock_fd = _acquire_lineage(lineage_id)
    if change := options.get("scope_change"):
        if parent_run_id == change["base_run_id"]:
            try:
                latest = _lineage_states(lineage_id)[-1]
                current, _ = _scope_change_basis(_load(parent_run_id), change["requirement"]["text"])
                if latest["id"] != parent_run_id or current != change:
                    raise HTTPException(409, "The approved baseline changed. Review the latest version.")
            except Exception:
                _release_file_lock(lineage_lock_fd)
                raise
    state = None
    try:
        sequences = []
        for earlier in _all_states():
            if (earlier.get("lineage_id") or earlier["id"]) == lineage_id:
                sequences.append(earlier.get("lineage_sequence", 0))
        state = {
            "id": run_id,
            "lineage_id": lineage_id,
            "lineage_sequence": max(sequences, default=0) + 1,
            "parent_run_id": parent_run_id,
            "supersedes_run_id": None,
            "status": "queued",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "steps": [],
            "result": None,
            "error": None,
            "input": {"transcript": transcript, **options, "start_date": start and start.isoformat()},
        }
        state["submission_response"] = {
            "run_id": run_id,
            "lineage_id": lineage_id,
            "parent_run_id": parent_run_id,
            "supersedes_run_id": None,
        }
        if idempotency_key_hash:
            state["idempotency_key_hash"] = idempotency_key_hash
            state["submission_fingerprint"] = submission_fingerprint
        _save(state)
        background.add_task(_execute, state, transcript, audio, options, lineage_lock_fd)
    except Exception:
        _release_file_lock(lineage_lock_fd)
        if state is not None:
            state.update(status="failed", error="The run could not be queued. Try again.")
            try:
                _save(state)
            except OSError:
                pass
        raise HTTPException(503, "The run could not be queued. Try again.") from None
    return _submission_response(state)


class DraftBody(BaseModel):
    body: str = Field(min_length=1, max_length=20000)


class SendDraft(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(max_length=200)


EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class ClarificationAnswer(BaseModel):
    clarification_id: str
    answer: str = Field(min_length=1, max_length=10000)
    complete: bool = False


class ClarificationReopening(BaseModel):
    clarification_id: str
    reason: str = Field(min_length=1, max_length=2000)
    evidence: str | None = Field(default=None, max_length=10000)
    blocking: bool | None = None


class ClarificationDeferral(BaseModel):
    clarification_id: str
    reason: str = Field(min_length=1, max_length=2000)


class Retry(BaseModel):
    transcript: str | None = None  # a corrected transcript, if needed
    answers: list[ClarificationAnswer] = Field(default_factory=list)
    reopenings: list[ClarificationReopening] = Field(default_factory=list)
    deferrals: list[ClarificationDeferral] = Field(default_factory=list)


@app.post("/runs/{run_id}/retry", status_code=202)
def retry(
    run_id: str,
    background: BackgroundTasks,
    body: Retry | None = None,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict:
    """A new run with the same input, or a corrected transcript. The old one is kept."""
    key_hash = _validate_idempotency_key(idempotency_key, "retry")
    state = _load(run_id)
    given = dict(state.get("input") or {})
    transcript = given.pop("transcript", "")
    submitted_answers = [item.model_dump() for item in body.answers] if body else []
    reopenings = [item.model_dump() for item in body.reopenings] if body else []
    deferrals = [item.model_dump() for item in body.deferrals] if body else []
    answer_ids = [item["clarification_id"] for item in submitted_answers]
    reopening_ids = [item["clarification_id"] for item in reopenings]
    deferral_ids = [item["clarification_id"] for item in deferrals]
    if len(set(answer_ids)) != len(answer_ids) or len(set(reopening_ids)) != len(reopening_ids) or len(set(deferral_ids)) != len(deferral_ids):
        raise HTTPException(422, "Each clarification can only be answered, reopened, or deferred once per revision")
    if any(not item["answer"].strip() for item in submitted_answers):
        raise HTTPException(422, "Clarification answers cannot be blank")
    if any(not item["reason"].strip() for item in reopenings + deferrals):
        raise HTTPException(422, "A lifecycle change justification is required")
    if any(item.get("evidence") is not None and not item["evidence"].strip() for item in reopenings):
        raise HTTPException(422, "Reopening evidence cannot be blank")
    if set(deferral_ids) & (set(answer_ids) | set(reopening_ids)):
        raise HTTPException(422, "A clarification cannot be answered/reopened and deferred in the same revision")
    current_records = _clarifications_for_state(state)
    records_by_id = {item["id"]: item for item in current_records}
    for record_id in reopening_ids:
        record = records_by_id.get(record_id)
        if not record or record["status"] not in ("resolved", "deferred"):
            raise HTTPException(409, "Only a resolved or deferred clarification can be reopened")
        reopening = next(item for item in reopenings if item["clarification_id"] == record_id)
        if record["status"] == "resolved" and not (
            (reopening.get("evidence") or "").strip()
            or (
                reopening.get("blocking") is not None
                and reopening["blocking"] != record.get("blocking")
            )
        ):
            raise HTTPException(409, "Reopening a resolved clarification requires new evidence or a changed blocking assessment")
    for record_id in answer_ids:
        record = records_by_id.get(record_id)
        if not record or (
            record["status"] in ("resolved", "deferred") and record_id not in reopening_ids
        ):
            raise HTTPException(409, "Reopen a resolved or deferred clarification before answering it")
    for record_id in deferral_ids:
        record = records_by_id.get(record_id)
        if not record or record["status"] not in ("open", "answered", "reopened"):
            raise HTTPException(409, "Only an open, answered, or reopened clarification can be deferred")
    if body and body.transcript is not None:
        if given.get("scope_change"):
            raise HTTPException(409, "The original transcript is fixed for this scope revision.")
        transcript = body.transcript.strip()
        allowed = state["status"] not in ("queued", "running")
    elif submitted_answers or reopenings or deferrals:
        allowed = state["status"] not in ("queued", "running")
    else:
        allowed = state["status"] in ("failed", "blocked")
    if not allowed or not transcript:
        raise HTTPException(409, "A finished run needs a transcript change, customer answer, or documented reopening.")
    given.pop("clarification_answers", None)
    given.pop("clarification_reopenings", None)
    given.pop("clarification_deferrals", None)
    if submitted_answers:
        given["clarification_answers"] = submitted_answers
    if reopenings:
        given["clarification_reopenings"] = reopenings
    if deferrals:
        given["clarification_deferrals"] = deferrals
    given["start_date"] = given["start_date"] and date.fromisoformat(given["start_date"])
    given["lineage_id"] = state.get("lineage_id") or state["id"]
    given["parent_run_id"] = state["id"]
    fingerprint = (
        _submission_fingerprint(
            transcript,
            None,
            given,
            operation="retry",
            source_run_id=state["id"],
            clarification_answers=submitted_answers,
            clarification_reopenings=reopenings,
            clarification_deferrals=deferrals,
        )
        if key_hash
        else None
    )
    return _queue(
        background,
        transcript,
        None,
        given,
        idempotency_key_hash=key_hash,
        submission_fingerprint=fingerprint,
    )


def _scope_recovery_candidate(state: dict) -> bool:
    result = state.get("result") or {}
    change = (state.get("input") or {}).get("scope_change") or {}
    requirement = result.get("confirmed_scope_deliverable") or {}
    return bool(
        change.get("base_run_id") and requirement.get("id") and requirement == change.get("requirement")
        and any(requirement["id"] in task.get("requirement_ids", [])
                for task in (result.get("estimation") or {}).get("tasks", []))
        and isinstance((result.get("financial") or {}).get("pricing"), dict)
        and isinstance((result.get("financial") or {}).get("assessment"), dict)
    )


def _public_recovery_candidate(state: dict) -> bool:
    result = state.get("result") or {}
    proposal = result.get("proposal") or {}
    draft = proposal.get("draft") or {}
    return bool(
        not (state.get("input") or {}).get("scope_change")
        and (result.get("estimation") or {}).get("tasks")
        and result.get("resource_plan")
        and not result.get("resource_plan_problems")
        and (result.get("financial") or {}).get("pricing")
        and isinstance(draft, dict) and draft.get("status") == "draft" and not draft.get("warnings")
        and any(isinstance(problem, str) and problem.startswith("forbidden wording: ")
                for problem in proposal.get("problems") or [])
    )


def _has_recheckable_proposal(state: dict) -> bool:
    result = state.get("result") or {}
    proposal = result.get("proposal") or {}
    review = result.get("risk_quality")
    problems = proposal.get("problems")
    return (
        state.get("status") == "blocked"
        and result.get("status") == "blocked"
        and isinstance(review, dict) and not review.get("blocking")
        and proposal.get("status") == "blocked"
        and isinstance(proposal.get("draft"), dict)
        and isinstance(problems, list) and bool(problems)
        and all(isinstance(problem, str) and (
            problem.startswith("unsupported functional wording: ")
            or ((_scope_recovery_candidate(state) or _public_recovery_candidate(state))
                and problem.startswith("forbidden wording: "))
        ) for problem in problems)
        and result.get("blocking_reasons") == [f"Proposal: {problem}" for problem in problems]
    )


def _finish_staged_proposal(state: dict, store: Path) -> dict:
    try:
        request = approvals.ensure_request(store, {
            **state["result"],
            "lineage_id": state["lineage_id"],
            "lineage_sequence": state["lineage_sequence"],
            "parent_run_id": state["parent_run_id"],
        })
        state.update(status=request["status"], supersedes_run_id=request.get("supersedes_run_id"))
        _save(state)
    except (approvals.ApprovalError, OSError):
        raise HTTPException(503, "Could not save the draft. Retry to recover it safely.") from None
    return _submission_response(state)


@app.post("/runs/{run_id}/revalidate-proposal")
def revalidate_proposal(run_id: str) -> dict:
    """Recheck a saved proposal from the latest revision, never call an agent."""
    original = _load(run_id)
    lineage_id = original.get("lineage_id") or original["id"]
    source_id = original["id"]
    descriptor = _acquire_lineage(lineage_id)
    try:
        source = _load(source_id)
        visibility = _visibility_path(source_id)
        if visibility.exists() and visibility.read_text() != "active":
            raise HTTPException(409, "Only an active run can be rechecked.")
        latest = _lineage_states(lineage_id)[-1]
        store = _approvals_store()
        if latest.get("proposal_rechecked_from") == source_id:
            if latest["status"] == "running":
                return _finish_staged_proposal(latest, store)
            return _submission_response(latest)
        if latest["id"] != source_id or not _has_recheckable_proposal(source):
            raise HTTPException(409, "Only the latest run blocked solely by proposal wording can be rechecked.")
        result = source["result"]
        draft = dict(result["proposal"]["draft"])
        baseline = None
        if _scope_recovery_candidate(source):
            base_id = source["input"]["scope_change"]["base_run_id"]
            approved = _load(base_id)
            if (approved.get("lineage_id") or approved["id"]) != lineage_id:
                raise HTTPException(409, "The approved baseline no longer belongs to this project.")
            if not approvals.is_approval_valid(store, base_id):
                raise HTTPException(409, "The approved baseline could not be verified.")
            baseline = _revision_request(base_id)
        elif approvals.has_lineage_requests(store, lineage_id):
            raise HTTPException(409, "This project already has an approval history. No prior proposal was changed.")
        try:
            today = datetime.now(timezone.utc).date()
            quote_date = date.fromisoformat(source["created_at"][:10])
            expires = date.fromisoformat(draft["valid_until"])
            if expires < today:
                raise HTTPException(409, "The stored offer expired. Rechecking cannot extend it.")
            pricing = result["financial"]["pricing"]
            plan = None if result.get("resource_plan_problems") else result.get("resource_plan")
            dto = build_dto(
                result["scope_requirements"], plan, pricing,
                customer_name=source["input"]["customer_name"], project_name=source["input"]["project_name"],
                today=quote_date, version=approvals.next_version(store, lineage_id) if baseline else "1",
                project_id=f"P-{source_id[:8]}",
                preserve_requirement_text=(result.get("confirmed_scope_deliverable") or {}).get("text") if baseline else None,
            )
            if dto["valid_until"] != expires.isoformat():
                raise HTTPException(409, "The validity settings changed. The stored offer was not changed.")
            if baseline:
                # Discard the blocked prose. Preserve the wording already approved for
                # unchanged scope, add only the confirmed and sized requirement, and
                # use the saved new estimate. The exact same disclosure gate still runs.
                copy_source = {**baseline["draft"], "scope_deliverables": baseline["deliverables"]}
                rendered_baseline = render(copy_source, baseline["dto"])
                if hashlib.sha256(rendered_baseline.encode()).hexdigest() != baseline["decision"]["document_sha256"]:
                    raise HTTPException(409, "The approved wording cannot be reconstructed exactly.")
                new_requirement = result["confirmed_scope_deliverable"]["text"]
                if new_requirement not in dto["requirements"]:
                    raise HTTPException(409, "The confirmed requirement is absent from the saved scope.")
                draft = {
                    "status": "draft", "warnings": [],
                    "summary": copy_source["summary"],
                    "scope_deliverables": [*copy_source["scope_deliverables"], new_requirement],
                    "price_total": dto["price"]["total_price"],
                    "price": f"{dto['price']['currency']} {dto['price']['total_price']}, excluding VAT.",
                    "timeline": "Preliminary, as stated in the proposal.",
                }
            elif _public_recovery_candidate(source):
                # Never publish the model's rejected prose. The entire saved
                # public basis still passes through the same disclosure gate.
                draft = draft_from_public_basis(dto)
            document, problems = check_draft(draft, dto, pricing)
        except (KeyError, TypeError, ValueError):
            raise HTTPException(409, "The saved proposal is incomplete. No proposal was created.") from None
        if document is None or problems:
            raise HTTPException(409, "The saved draft still fails proposal validation. No proposal was created.")

        child_id = str(uuid4())
        check_time = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        metrics = {"executed": 0, "reused": 1}
        child_result = {**result, "run_id": child_id, "status": "awaiting_approval", "blocking_reasons": [],
                        "execution_metrics": metrics, "executed_agents": [], "reused_agents": ["proposal-agent"],
                        "proposal": {"status": "draft", "document": document, "draft": draft, "dto": dto}}
        child_result.pop("blocking_issues", None)
        child = {
            "id": child_id, "lineage_id": lineage_id, "lineage_sequence": latest.get("lineage_sequence", 0) + 1,
            "parent_run_id": source_id, "supersedes_run_id": None, "proposal_rechecked_from": source_id,
            "status": "running", "created_at": check_time, "result": child_result, "error": None,
            "input": source["input"], "clarifications": _clarifications_for_state(source),
            "steps": [{"name": "proposal-agent", "status": "done", "started_at": check_time, "ended_at": check_time}],
            "execution_metrics": metrics, "executed_agents": [], "reused_agents": ["proposal-agent"],
        }
        # Save the validated result before creating approval state, as the full
        # pipeline does. Startup or a repeated click can finish a partial write.
        _save(child)
        return _finish_staged_proposal(child, store)
    finally:
        _release_file_lock(descriptor)


def _revision_request(run_id: str) -> dict:
    request = _request(run_id)
    if request["status"] not in {"approved", "awaiting_approval"} or not isinstance(request.get("dto"), dict):
        raise HTTPException(409, "Open a current proposal before discussing revisions.")
    return request


class ProposalMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class ProposalDiscussion(BaseModel):
    messages: list[ProposalMessage] = Field(min_length=1, max_length=8)


@app.post("/runs/{run_id}/proposal-discussion")
def proposal_discussion(run_id: str, body: ProposalDiscussion) -> dict:
    request = _revision_request(run_id)
    if body.messages[-1].role != "user" or not body.messages[-1].text.strip():
        raise HTTPException(422, "Enter a change or question to discuss.")
    # No transcript, internal pricing, risk reports, team metadata or instructions
    # from the proposal are sent. This assistant has no tools or write permissions.
    dto = request["dto"]
    context = {
        "requirements": [text[:800] for text in dto.get("requirements", [])[:50]],
        "exclusions": [text[:800] for text in dto.get("exclusions", [])[:30]],
        "assumptions": [text[:800] for text in dto.get("assumptions", [])[:30]],
        "summary": request["draft"].get("summary", "")[:3000],
        "deliverables": [text[:800] for text in request.get("deliverables", [])[:50]],
    }
    try:
        impact, reply = discuss_proposal(context, [message.model_dump() for message in body.messages])
    except DiscussionUnavailable as error:
        raise HTTPException(503, str(error)) from None
    return {"reply": reply, "impact": impact}


class ScopeAddition(BaseModel):
    requirement: str = Field(min_length=1, max_length=1200)


class ScopeConfirmation(ScopeAddition):
    preview_id: str = Field(pattern=r"^[a-f0-9]{64}$")


def _scope_change_basis(source: dict, text: str) -> tuple[dict, dict]:
    request = _revision_request(source["id"])
    store = _approvals_store()
    if request["status"] != "approved" or not approvals.is_approval_valid(store, source["id"]):
        raise HTTPException(409, "An unchanged approved proposal is required.")
    visibility = _visibility_path(source["id"])
    if visibility.exists() and visibility.read_text() != "active":
        raise HTTPException(409, "Only active proposals can be revised.")
    result = source.get("result") or {}
    scope = result.get("scope_requirements") or {}
    if not (source["input"].get("transcript") and result.get("meeting_intelligence")
            and result.get("agent_input_fingerprints", {}).get("meeting_intelligence") and scope):
        raise HTTPException(409, "This proposal has no verified meeting checkpoint. No agents were started.")
    text = text.strip()
    if not text:
        raise HTTPException(422, "Enter one new functional requirement.")
    existing = [row for field in ("functional_requirements", "non_functional_requirements")
                for row in scope.get(field, [])]
    if any(row["text"].strip().casefold() == text.casefold() for row in existing):
        raise HTTPException(422, "This requirement is already in the approved scope.")
    ids = {row["id"] for row in existing}
    number = next(i for i in range(1, len(ids) + 2) if f"FR-{i}" not in ids)
    requirement = {"id": f"FR-{number}", "text": text}
    basis = [source["id"], request["document_sha256"], requirement]
    digest = hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return (
        {"base_run_id": source["id"], "requirement": requirement, "preview_id": digest},
        {"preview_id": digest, "requirement": requirement, "base_version": request["version"]},
    )


@app.post("/runs/{run_id}/scope-revision-preview")
def preview_scope_revision(run_id: str, body: ScopeAddition) -> dict:
    _, preview = _scope_change_basis(_load(run_id), body.requirement)
    return preview


@app.post("/runs/{run_id}/scope-revision", status_code=202)
def confirm_scope_revision(run_id: str, body: ScopeConfirmation, background: BackgroundTasks) -> dict:
    source = _load(run_id)
    change, _ = _scope_change_basis(source, body.requirement)
    if change["preview_id"] != body.preview_id:
        raise HTTPException(409, "The change no longer matches the preview. Review it again.")
    original = source["input"]
    given = {key: original[key] for key in ("market", "customer_name", "project_name", "company_pricing_reference") if key in original}
    given.update(
        start_date=date.fromisoformat(original["start_date"]) if original.get("start_date") else None,
        lineage_id=source.get("lineage_id") or source["id"], parent_run_id=source["id"], scope_change=change,
    )
    return _queue(background, original["transcript"], None, given,
                  idempotency_key_hash=body.preview_id, submission_fingerprint=body.preview_id)


class EditorialPreview(BaseModel):
    terms: list[Literal["Resent", "Postgres SQL"]] = Field(min_length=1, max_length=2)


class EditorialConfirmation(EditorialPreview):
    preview_id: str = Field(pattern=r"^[a-f0-9]{64}$")


@app.post("/runs/{run_id}/proposal-revision-preview")
def preview_proposal_revision(run_id: str, body: EditorialPreview) -> dict:
    request = _revision_request(run_id)
    digest, changes, _ = correction_preview(request, body.terms)
    return {"preview_id": digest, "changes": changes}


@app.post("/runs/{run_id}/proposal-revision")
def save_proposal_revision(run_id: str, body: EditorialConfirmation) -> dict:
    source = _load(run_id)
    source_id = source["id"]
    lineage_id = source.get("lineage_id") or source_id
    descriptor = _acquire_lineage(lineage_id)
    try:
        latest = _lineage_states(lineage_id)[-1]
        store = _approvals_store()
        if (latest.get("editorial_parent") == source_id
                and latest.get("editorial_preview_id") == body.preview_id):
            return _finish_staged_proposal(latest, store) if latest["status"] == "running" else _submission_response(latest)
        if latest["id"] != source_id:
            raise HTTPException(409, "A newer run exists. Open that run before saving a revision.")
        visibility = _visibility_path(source_id)
        if visibility.exists() and visibility.read_text() != "active":
            raise HTTPException(409, "Only active proposals can be revised.")
        request = _revision_request(source_id)
        digest, changes, draft = correction_preview(request, body.terms)
        if digest != body.preview_id or not changes:
            raise HTTPException(409, "The preview is stale or empty. Check the proposal again.")
        if date.fromisoformat(request["valid_until"]) < datetime.now(timezone.utc).date():
            raise HTTPException(409, "The proposal expired. Its price and dates must be reviewed.")
        if request["status"] == "approved" and not approvals.is_approval_valid(store, source_id):
            raise HTTPException(409, "The approved proposal was changed. No revision was created.")
        dto = {**request["dto"], "proposal_version": approvals.next_version(store, lineage_id),
               "valid_until": request["valid_until"]}
        prior = source["result"]
        pricing = prior["financial"]["pricing"]
        document, problems = check_draft(draft, dto, pricing)
        if document is None or problems:
            raise HTTPException(409, "The new wording did not pass proposal validation.")

        child_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        metrics = {"executed": 0, "reused": 1}
        result = {**prior, "run_id": child_id, "status": "awaiting_approval", "blocking_reasons": [],
                  "execution_metrics": metrics, "executed_agents": [], "reused_agents": ["proposal-agent"],
                  "proposal": {"status": "draft", "document": document, "draft": draft, "dto": dto}}
        result.pop("blocking_issues", None)
        child = {
            "id": child_id, "lineage_id": lineage_id, "lineage_sequence": latest.get("lineage_sequence", 0) + 1,
            "parent_run_id": source_id, "supersedes_run_id": None, "proposal_rechecked_from": source_id,
            "editorial_parent": source_id, "editorial_preview_id": digest,
            "status": "running", "created_at": now, "result": result, "error": None,
            "input": source["input"], "clarifications": _clarifications_for_state(source),
            "steps": [{"name": "proposal-agent", "status": "done", "started_at": now, "ended_at": now}],
            "execution_metrics": metrics, "executed_agents": [], "reused_agents": ["proposal-agent"],
        }
        # A decision may arrive while the revision is being rendered. Serialize
        # the last freshness check with approval changes, then stage the result.
        with approvals.lineage_guard(store, lineage_id):
            fresh = _revision_request(source_id)
            if correction_preview(fresh, body.terms)[0] != body.preview_id:
                raise HTTPException(409, "The proposal changed. Generate a new preview.")
            _save(child)
        return _finish_staged_proposal(child, store)
    finally:
        _release_file_lock(descriptor)


@app.get("/runs/{run_id}/implementation-checklist")
def get_implementation_checklist(run_id: str) -> dict:
    request = _request(run_id)
    if request["status"] != "approved" or not approvals.is_approval_valid(_approvals_store(), request["id"]):
        raise HTTPException(409, "An unchanged, approved proposal is required to create an implementation checklist.")
    return implementation_checklist(request, (_load(run_id).get("result") or {}).get("confirmed_scope_deliverable"))


class RunVisibility(BaseModel):
    visibility: Literal["active", "archived", "trash"]


def _visibility_path(run_id: str) -> Path:
    return RUNS / "visibility" / _state_file(run_id).name


@app.post("/runs/{run_id}/visibility")
def change_visibility(run_id: str, change: RunVisibility) -> RunVisibility:
    _load(run_id)
    path = _visibility_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as temporary:
        temporary.write(change.visibility)
    try:
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)
    return change


@app.get("/runs")
def list_runs() -> list[dict]:
    """Newest first, with what a list needs."""
    approvals.reconcile_all_lineages(_approvals_store())
    requests = {r["id"]: r for r in approvals.list_requests(_approvals_store())}
    runs = []
    for state in _all_states():
        given = state.get("input") or {}
        result = state.get("result") or {}
        request = requests.get(state["id"])
        pricing = (result.get("financial") or {}).get("pricing") or {}
        document = (result.get("proposal") or {}).get("dto") or {}
        clarifications_for_run = _clarifications_for_state(state)
        clarification_progress = state.get("clarification_progress") or {}
        visibility_path = _visibility_path(state["id"])
        visibility = visibility_path.read_text() if visibility_path.exists() else "active"
        runs.append(
            {
                "id": state["id"],
                "visibility": visibility,
                "created_at": state["created_at"],
                "lineage_sequence": state.get("lineage_sequence", 0),
                "status": request["status"] if request else state["status"],
                "approval_status": request["status"] if request else None,
                "has_contract_draft": bool(request and request["status"] == "approved"
                                           and _has_contract(state["id"])),
                "lineage_id": state.get("lineage_id") or state["id"],
                "parent_run_id": state.get("parent_run_id"),
                "supersedes_run_id": state.get("supersedes_run_id")
                or (request and request.get("supersedes_run_id")),
                "proposal_version": request and request["version"],
                "customer_name": given.get("customer_name") or document.get("customer_name", ""),
                "project_name": given.get("project_name") or document.get("project_name", ""),
                "total_price": pricing.get("total_price"),
                "currency": pricing.get("currency"),
                "margin_percent": pricing.get("margin_percent"),
                "margin_status": pricing.get("status"),
                "open_questions": sum(
                    item["status"] in ("open", "reopened") for item in clarifications_for_run
                ),
                "clarification_rounds": max(0, state.get("lineage_sequence", 1) - 1),
                "open_clarifications": sum(
                    item["status"] in ("open", "reopened") for item in clarifications_for_run
                ),
                "new_clarifications": clarification_progress.get("new_questions"),
                "repeated_clarifications": clarification_progress.get("repeated_questions"),
                "resolved_clarifications": clarification_progress.get("resolved_questions"),
                "agent_executions": (state.get("execution_metrics") or {}).get("executed"),
                "stalled_clarification": clarification_progress.get("stalled"),
            }
        )
    return sorted(runs, key=lambda run: run["created_at"], reverse=True)


def _lineage_history(lineage_id: str) -> list[dict]:
    requests = {request["id"]: request for request in approvals.list_requests(_approvals_store())}
    history = []
    for state in _all_states():
        if (state.get("lineage_id") or state["id"]) != lineage_id:
            continue
        request = requests.get(state["id"])
        history.append(
            {
                "id": state["id"],
                "created_at": state["created_at"],
                "lineage_sequence": state.get("lineage_sequence", 0),
                "status": request["status"] if request else state["status"],
                "approval_status": request["status"] if request else None,
                "proposal_version": request and request["version"],
                "parent_run_id": state.get("parent_run_id"),
                "supersedes_run_id": state.get("supersedes_run_id")
                or (request and request.get("supersedes_run_id")),
            }
        )
    return sorted(history, key=lambda run: (run["lineage_sequence"], run["created_at"]))


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    """The owner's view, including internal figures."""
    approvals.reconcile_all_lineages(_approvals_store())
    state = _load(run_id)
    state.pop("idempotency_key_hash", None)
    state.pop("submission_fingerprint", None)
    state.pop("submission_response", None)
    given = state.pop("input", None) or {}
    document = ((state.get("result") or {}).get("proposal") or {}).get("dto") or {}
    for key in ("customer_name", "project_name"):
        state[key] = given.get(key) or document.get(key, "")
    state["transcript"] = given.get("transcript", "")
    state["clarifications"] = _clarifications_for_state(state)
    try:
        request = approvals.find_request(_approvals_store(), state["id"])
        state["approval_status"] = request["status"]
        state["has_contract_draft"] = request["status"] == "approved" and _has_contract(state["id"])
        state["proposal_version"] = request["version"]
        state["supersedes_run_id"] = state.get("supersedes_run_id") or request.get("supersedes_run_id")
        state["status"] = request["status"]
    except approvals.ApprovalError:
        state["approval_status"] = None
        state["has_contract_draft"] = False
        state["proposal_version"] = None
    state["lineage_id"] = state.get("lineage_id") or state["id"]
    state["parent_run_id"] = state.get("parent_run_id")
    state["lineage_history"] = _lineage_history(state["lineage_id"])
    saved_basis = {**state, "input": given}
    state["can_revalidate_proposal"] = _has_recheckable_proposal(saved_basis)
    state["can_rebuild_scope_proposal"] = state["can_revalidate_proposal"] and _scope_recovery_candidate(saved_basis)
    state["can_rebuild_public_proposal"] = state["can_revalidate_proposal"] and _public_recovery_candidate(saved_basis)
    return state


@app.get("/runs/{run_id}/proposal")
def get_proposal(run_id: str) -> dict:
    """The customer view only."""
    approvals.reconcile_all_lineages(_approvals_store())
    request = _request(run_id)
    approved = approvals.is_approval_valid(_approvals_store(), request["id"])
    document = request["document"]
    if approved:
        document = (_approvals_store() / request["id"] / "approved.md").read_text(encoding="utf-8")
    elif request.get("superseded_from_status") == "approved":
        historical_approval = _approvals_store() / request["id"] / "approved.md"
        if historical_approval.exists():
            document = historical_approval.read_text(encoding="utf-8")
    return {
        "status": request["status"],
        "approved": approved,
        "version": request["version"],
        "valid_until": request["valid_until"],
        "required_acknowledgements": [item["code"] for item in request["required_acknowledgements"]],
        "document": document,
        "lineage_id": request.get("lineage_id") or request["id"],
        "parent_run_id": request.get("parent_run_id"),
        "supersedes_run_id": request.get("supersedes_run_id"),
    }


from .agents import support_agents  # noqa: E402


class TeamRequest(BaseModel):
    data: dict = {}


class KnowledgeRequest(BaseModel):
    question: str


def _documents_in_database() -> bool:
    """Drafts and contract text in PostgreSQL when DOCUMENTS_BACKEND=postgres. Files remain the default."""
    return os.environ.get("DOCUMENTS_BACKEND", "").strip().lower() == "postgres"


def _has_contract(run_id: str) -> bool:
    if _documents_in_database():
        return _with_connection(lambda c: has_contract(_approvals_store(), run_id, c))
    return has_contract(_approvals_store(), run_id)


def _with_connection(action):
    from . import database

    connection = database.connect()
    try:
        return action(connection)
    finally:
        connection.close()


@app.post("/runs/{run_id}/drafts/{kind}")
def save_draft(run_id: str, kind: str, request: DraftBody) -> dict:
    """Append a draft version. Saving sends nothing."""
    if kind not in drafts.KINDS:
        raise HTTPException(404, "Not found")
    try:
        if _documents_in_database():
            from . import pg_drafts
            return _with_connection(lambda c: pg_drafts.save_version(c, run_id, kind, request.body))
        return drafts.save_version(RUNS, run_id, kind, request.body)
    except drafts.DraftError as error:
        raise HTTPException(409, str(error)) from None


@app.get("/runs/{run_id}/drafts/{kind}")
def reopen_draft(run_id: str, kind: str) -> dict:
    """Latest draft version. Reopening sends and changes nothing."""
    if kind not in drafts.KINDS:
        raise HTTPException(404, "Not found")
    if _documents_in_database():
        from . import pg_drafts
        record = _with_connection(lambda c: pg_drafts.reopen(c, run_id, kind))
    else:
        record = drafts.reopen(RUNS, run_id, kind)
    if record is None:
        raise HTTPException(404, "Not found")
    return record


@app.post("/runs/{run_id}/drafts/{kind}/{version}/send")
def send_draft_version(run_id: str, kind: str, version: int, request: SendDraft) -> dict:
    """Send one stored draft version once. Off unless OUTBOUND_SEND_ENABLED=true; nothing sends otherwise."""
    if not outbound.enabled():
        raise HTTPException(404, "Not found")
    if not EMAIL_PATTERN.fullmatch(request.to.strip()) or not request.subject.strip() or len(request.subject) > 200:
        raise HTTPException(422, "A valid recipient and subject are required")
    if kind not in drafts.KINDS:
        raise HTTPException(404, "Not found")
    try:
        transport = outbound.transport_for(run_id, kind, version, request.to.strip(), request.subject.strip())
        if _documents_in_database():
            from . import pg_drafts
            record = _with_connection(lambda c: pg_drafts.send(c, run_id, kind, version, transport))
        else:
            record = drafts.send(RUNS, run_id, kind, version, transport)
    except outbound.OutboundDisabled:
        raise HTTPException(503, "Sending is not configured") from None
    except drafts.DraftError as error:
        raise HTTPException(409, str(error)) from None
    except outbound.OutboundRejected:
        raise HTTPException(502, "The mail provider did not accept the message") from None
    return {"version": record["version"], "sent": record["sent"]}


@app.post("/support/team-overview")
def support_team_overview(request: TeamRequest) -> dict:
    """Read-only overview from the team-resource agent. Off unless V2_SUPPORT_AGENTS=true."""
    try:
        return support_agents.team_overview(request.data)
    except support_agents.SupportAgentsDisabled:
        raise HTTPException(404, "Not found") from None


@app.post("/support/technical-answer")
def support_technical_answer(request: KnowledgeRequest) -> dict:
    """Read-only answer from the technical-knowledge agent. Off unless V2_SUPPORT_AGENTS=true."""
    if not request.question.strip() or len(request.question) > 2000:
        raise HTTPException(422, "Question must be 1 to 2000 characters")
    try:
        return support_agents.technical_answer(request.question)
    except support_agents.SupportAgentsDisabled:
        raise HTTPException(404, "Not found") from None


@app.post("/transcriptions")
def create_transcription(audio: UploadFile = File(...)) -> dict:
    """Audio to text, so that the owner can correct it before starting a run."""
    folder = Path(tempfile.mkdtemp())
    recording = None
    try:
        saved = folder / f"audio{Path(audio.filename or '').suffix[:8]}"
        with saved.open("wb") as target:
            shutil.copyfileobj(audio.file, target)
        if recording_store.enabled():
            try:
                recording = recording_store.store(saved)
            except recording_store.RecordingStoreError as error:
                raise HTTPException(503, str(error)) from None
        transcript = transcribe(saved)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(502, describe_error(error)) from None
    finally:
        shutil.rmtree(folder, ignore_errors=True)  # local copy is always removed
    return {"transcript": as_text(transcript), "duration_ms": transcript["duration_ms"],
            "recording": recording}


class Approval(BaseModel):
    decision: str  # approve, reject or request_changes
    by: str
    comment: str = ""
    accept: list[str] = []
    valid_until: str = ""


@app.post("/runs/{run_id}/approval")
def decide(run_id: str, approval: Approval) -> dict:
    request = _request(run_id)
    try:
        updated = approvals.decide(
            _approvals_store(),
            request["id"],
            approval.decision,
            approval.by,
            approval.comment,
            tuple(approval.accept),
            valid_until=approval.valid_until,
        )
    except approvals.ApprovalError as error:
        raise HTTPException(409, str(error)) from None
    return {"status": updated["status"], "valid_until": updated["valid_until"]}


class Contract(BaseModel):
    customer_org_no: str = ""
    customer_address: str = ""


@app.get("/runs/{run_id}/contract")
def get_contract(run_id: str) -> dict:
    request = _request(run_id)
    try:
        if _documents_in_database():
            document = _with_connection(lambda c: read_contract(_approvals_store(), request, c))
        else:
            document = read_contract(_approvals_store(), request)
    except approvals.ApprovalError as error:
        raise HTTPException(409, str(error)) from None
    return {"document": document}


@app.post("/runs/{run_id}/contract")
def contract(run_id: str, details: Contract) -> dict:
    request = _request(run_id)
    try:
        if _documents_in_database():
            from .contract import create_contract_text, save_contract_text
            text = create_contract_text(_approvals_store(), request["id"], details.customer_org_no,
                                        details.customer_address)
            _with_connection(lambda c: save_contract_text(c, request["id"], text))
        else:
            path = create_contract(_approvals_store(), request["id"], details.customer_org_no,
                                   details.customer_address)
            text = path.read_text(encoding="utf-8")
    except approvals.ApprovalError as error:
        raise HTTPException(409, str(error)) from None
    return {"status": "draft, requires legal review", "document": text}


def _request(run_id: str) -> dict:
    state = _load(run_id)
    try:
        return approvals.find_request(_approvals_store(), state["id"])
    except approvals.ApprovalError:
        raise HTTPException(404, "This run has no proposal") from None

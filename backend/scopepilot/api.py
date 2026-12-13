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
import os
import secrets
import shutil
import tempfile
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, FastAPI, File, Form, Header, HTTPException, Request, Security, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel

from . import approvals, diagnostics, progress, telemetry
from .agents.foundry_client import describe_error
from .config import setting
from .contract import create_contract
from .orchestrator import run_chain
from .pricing_tool import MARKETS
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


def _save(state: dict) -> None:
    path = _state_file(state["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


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
    encoded = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _find_idempotent_run(key_hash: str) -> dict | None:
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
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
    while (index := transcript.find(phrase, start)) >= 0:
        end = index + len(phrase)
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
    path = _state_file(run_id)
    if not path.exists():
        raise HTTPException(404, "Unknown run")
    return json.loads(path.read_text(encoding="utf-8"))


def _execute(state: dict, transcript: str, audio: Path | None, options: dict, lineage_lock_fd: int) -> None:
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
            result = run_chain(
                transcript,
                run_id=state["id"],
                proposal_version=approvals.next_version(RUNS / "approvals", state["lineage_id"]),
                **options,
            )
        if issues := _proposal_transcript_issues(result, state["input"].get("transcript", transcript)):
            result["blocking_issues"] = issues
        state["result"] = result
        _save(state)
        if result.get("proposal", {}).get("status") == "draft":
            request = approvals.create_request(
                RUNS / "approvals",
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
        state.update(status="failed", error=describe_error(error))
    finally:
        try:
            if audio:
                shutil.rmtree(audio.parent, ignore_errors=True)
            _save(state)
        finally:
            _release_file_lock(lineage_lock_fd)


@asynccontextmanager
async def lifespan(app: FastAPI):
    telemetry.configure()
    # Only recover runs whose lineage lock is not held by another live worker.
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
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
                            RUNS / "approvals",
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
    approvals.reconcile_all_lineages(RUNS / "approvals")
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
    if request.url.path == "/health" or request.method == "OPTIONS" or docs_page:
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
    lineage_lock_fd = _acquire_lineage(lineage_id)
    state = None
    try:
        sequences = []
        for path in (RUNS / "api").glob("*.json"):
            earlier = json.loads(path.read_text(encoding="utf-8"))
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


class Retry(BaseModel):
    transcript: str | None = None  # a corrected transcript, or one with the customer's answers added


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
    if body and body.transcript is not None:
        # A corrected or clarified transcript starts a new run from any finished one.
        transcript = body.transcript.strip()
        allowed = state["status"] not in ("queued", "running")
    else:
        allowed = state["status"] in ("failed", "blocked")
    if not allowed or not transcript:
        raise HTTPException(409, "Only a failed or blocked run can be run again as it is. A finished run needs a new transcript")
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


@app.get("/runs")
def list_runs() -> list[dict]:
    """Newest first, with what a list needs."""
    approvals.reconcile_all_lineages(RUNS / "approvals")
    requests = {r["id"]: r for r in approvals.list_requests(RUNS / "approvals")}
    runs = []
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
        given = state.get("input") or {}
        result = state.get("result") or {}
        request = requests.get(state["id"])
        pricing = (result.get("financial") or {}).get("pricing") or {}
        document = (result.get("proposal") or {}).get("dto") or {}
        runs.append(
            {
                "id": state["id"],
                "created_at": state["created_at"],
                "lineage_sequence": state.get("lineage_sequence", 0),
                "status": request["status"] if request else state["status"],
                "approval_status": request["status"] if request else None,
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
                "open_questions": len((result.get("scope_requirements") or {}).get("open_questions", [])),
            }
        )
    return sorted(runs, key=lambda run: run["created_at"], reverse=True)


def _lineage_history(lineage_id: str) -> list[dict]:
    requests = {request["id"]: request for request in approvals.list_requests(RUNS / "approvals")}
    history = []
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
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
    approvals.reconcile_all_lineages(RUNS / "approvals")
    state = _load(run_id)
    state.pop("idempotency_key_hash", None)
    state.pop("submission_fingerprint", None)
    state.pop("submission_response", None)
    given = state.pop("input", None) or {}
    document = ((state.get("result") or {}).get("proposal") or {}).get("dto") or {}
    for key in ("customer_name", "project_name"):
        state[key] = given.get(key) or document.get(key, "")
    state["transcript"] = given.get("transcript", "")
    try:
        request = approvals.find_request(RUNS / "approvals", state["id"])
        state["approval_status"] = request["status"]
        state["proposal_version"] = request["version"]
        state["supersedes_run_id"] = state.get("supersedes_run_id") or request.get("supersedes_run_id")
        state["status"] = request["status"]
    except approvals.ApprovalError:
        state["approval_status"] = None
        state["proposal_version"] = None
    state["lineage_id"] = state.get("lineage_id") or state["id"]
    state["parent_run_id"] = state.get("parent_run_id")
    state["lineage_history"] = _lineage_history(state["lineage_id"])
    return state


@app.get("/runs/{run_id}/proposal")
def get_proposal(run_id: str) -> dict:
    """The customer view only."""
    approvals.reconcile_all_lineages(RUNS / "approvals")
    request = _request(run_id)
    approved = approvals.is_approval_valid(RUNS / "approvals", request["id"])
    document = request["document"]
    if approved:
        document = (RUNS / "approvals" / request["id"] / "approved.md").read_text(encoding="utf-8")
    elif request.get("superseded_from_status") == "approved":
        historical_approval = RUNS / "approvals" / request["id"] / "approved.md"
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


@app.post("/transcriptions")
def create_transcription(audio: UploadFile = File(...)) -> dict:
    """Audio to text, so that the owner can correct it before starting a run."""
    folder = Path(tempfile.mkdtemp())
    try:
        saved = folder / f"audio{Path(audio.filename or '').suffix[:8]}"
        with saved.open("wb") as target:
            shutil.copyfileobj(audio.file, target)
        transcript = transcribe(saved)
    except Exception as error:
        raise HTTPException(502, describe_error(error)) from None
    finally:
        shutil.rmtree(folder, ignore_errors=True)  # the recording is not kept
    return {"transcript": as_text(transcript), "duration_ms": transcript["duration_ms"]}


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
            RUNS / "approvals",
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


@app.post("/runs/{run_id}/contract")
def contract(run_id: str, details: Contract) -> dict:
    request = _request(run_id)
    try:
        path = create_contract(RUNS / "approvals", request["id"], details.customer_org_no, details.customer_address)
    except approvals.ApprovalError as error:
        raise HTTPException(409, str(error)) from None
    return {"status": "draft, requires legal review", "document": path.read_text(encoding="utf-8")}


def _request(run_id: str) -> dict:
    state = _load(run_id)
    try:
        return approvals.find_request(RUNS / "approvals", state["id"])
    except approvals.ApprovalError:
        raise HTTPException(404, "This run has no proposal") from None

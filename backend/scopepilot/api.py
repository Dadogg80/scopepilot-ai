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

import json
import os
import secrets
import shutil
import tempfile
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, Security, UploadFile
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


def _load(run_id: str) -> dict:
    path = _state_file(run_id)
    if not path.exists():
        raise HTTPException(404, "Unknown run")
    return json.loads(path.read_text(encoding="utf-8"))


def _execute(state: dict, transcript: str, audio: Path | None, options: dict) -> None:
    def follow(record: dict) -> None:
        state["steps"] = [s for s in state["steps"] if s["name"] != record["name"]] + [record]
        _save(state)

    state["status"] = "running"
    _save(state)
    try:
        with progress.listen(follow):
            if audio:
                with progress.step("transcription"):
                    transcript = as_text(transcribe(audio))
                state["input"]["transcript"] = transcript  # so that a retry can reuse it
            customer, project = options["customer_name"], options["project_name"]
            result = run_chain(
                transcript,
                run_id=state["id"],
                proposal_version=approvals.next_version(RUNS / "approvals", customer, project),
                **options,
            )
        if result.get("proposal", {}).get("status") == "draft":
            approvals.create_request(RUNS / "approvals", result)
        state.update(status=result["status"], result=result)
    except Exception as error:
        state.update(status="failed", error=describe_error(error))
    finally:
        if audio:
            shutil.rmtree(audio.parent, ignore_errors=True)
        _save(state)


@asynccontextmanager
async def lifespan(app: FastAPI):
    telemetry.configure()
    # A run cannot survive a restart; say so instead of showing it as running.
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["status"] in ("queued", "running"):
            _save({**state, "status": "failed", "error": "The server stopped during the run"})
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
) -> dict:
    if bool(transcript.strip()) == bool(audio):
        raise HTTPException(422, "Send either a transcript or an audio file")
    if market not in MARKETS:
        raise HTTPException(422, f"market must be one of {', '.join(MARKETS)}")
    saved = None
    if audio:
        saved = Path(tempfile.mkdtemp()) / f"audio{Path(audio.filename or '').suffix[:8]}"
        with saved.open("wb") as target:
            shutil.copyfileobj(audio.file, target)

    options = {
        "market": market,
        "start_date": start_date,
        "customer_name": customer_name.strip(),
        "project_name": project_name.strip(),
    }
    return _queue(background, transcript, saved, options)


def _queue(background: BackgroundTasks, transcript: str, audio: Path | None, options: dict) -> dict:
    start = options["start_date"]
    state = {
        "id": str(uuid4()),
        "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "steps": [],
        "result": None,
        "error": None,
        "input": {"transcript": transcript, **options, "start_date": start and start.isoformat()},
    }
    _save(state)
    background.add_task(_execute, state, transcript, audio, options)
    return {"run_id": state["id"]}


class Retry(BaseModel):
    transcript: str | None = None  # a corrected transcript, or one with the customer's answers added


@app.post("/runs/{run_id}/retry", status_code=202)
def retry(run_id: str, background: BackgroundTasks, body: Retry | None = None) -> dict:
    """A new run with the same input, or a corrected transcript. The old one is kept."""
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
    return _queue(background, transcript, None, given)


@app.get("/runs")
def list_runs() -> list[dict]:
    """Newest first, with what a list needs."""
    statuses = {r["id"]: r["status"] for r in approvals.list_requests(RUNS / "approvals")}
    runs = []
    for path in (RUNS / "api").glob("*.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
        given = state.get("input") or {}
        result = state.get("result") or {}
        pricing = (result.get("financial") or {}).get("pricing") or {}
        document = (result.get("proposal") or {}).get("dto") or {}
        runs.append(
            {
                "id": state["id"],
                "created_at": state["created_at"],
                "status": statuses.get(state["id"], state["status"]),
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


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    """The owner's view, including internal figures."""
    state = _load(run_id)
    given = state.pop("input", None) or {}
    document = ((state.get("result") or {}).get("proposal") or {}).get("dto") or {}
    for key in ("customer_name", "project_name"):
        state[key] = given.get(key) or document.get(key, "")
    state["transcript"] = given.get("transcript", "")
    try:
        state["approval_status"] = approvals.find_request(RUNS / "approvals", state["id"])["status"]
    except approvals.ApprovalError:
        state["approval_status"] = None
    return state


@app.get("/runs/{run_id}/proposal")
def get_proposal(run_id: str) -> dict:
    """The customer view only."""
    request = _request(run_id)
    approved = approvals.is_approval_valid(RUNS / "approvals", request["id"])
    document = request["document"]
    if approved:
        document = (RUNS / "approvals" / request["id"] / "approved.md").read_text(encoding="utf-8")
    return {
        "status": request["status"],
        "approved": approved,
        "version": request["version"],
        "valid_until": request["valid_until"],
        "required_acknowledgements": [item["code"] for item in request["required_acknowledgements"]],
        "document": document,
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

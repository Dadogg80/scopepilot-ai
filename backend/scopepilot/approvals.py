"""The owner's approval of a proposal draft (docs/05 chapters 6, 8 and 9).

File based, for one local user (ADR-055). One folder per proposal:

    request.json   what is proposed, on what basis, and its current status
    draft.md       the draft, marked as not approved
    approved.md    written only when the owner approves

and one append-only audit.jsonl for all decisions. Statuses follow
diagrams/task-status.mmd: awaiting_approval, then approved or needs_revision.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from .pg_approval_store import PgRequestStore
from typing import Iterator

from .proposal import render

DRAFT_BANNER = "> **DRAFT – not approved. Do not send.**\n\n"
DECISIONS = {"approve": "approved", "reject": "needs_revision", "request_changes": "needs_revision"}


class ApprovalError(RuntimeError):
    """The decision is not allowed. Safe to print."""


@contextmanager
def lineage_guard(store: Path, lineage_id: str) -> Iterator[None]:
    """Serialize proposal lifecycle changes within one lineage across workers."""
    if isinstance(store, PgRequestStore):
        with store.lineage_lock(lineage_id):
            yield
        return
    lock_dir = store / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_name = hashlib.sha256(lineage_id.encode("utf-8")).hexdigest() + ".lock"
    descriptor = os.open(lock_dir / lock_name, os.O_CREAT | os.O_RDWR, 0o600)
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


def required_acknowledgements(result: dict) -> list[dict]:
    """What the owner must accept by name before the proposal can be approved."""
    pricing = result["financial"]["pricing"]
    required = []
    if pricing["status"] != "green":
        code = f"{pricing['status']}_margin"
        required.append({"code": code, "text": f"Margin is {pricing['margin_percent']} % ({pricing['status']})."})
    if result["financial"]["assessment"].get("below_floor"):
        required.append({"code": "below_floor", "text": f"The price is below the floor of {pricing['floor_price']}."})
    findings = result.get("risk_quality", {}).get("findings", [])
    if findings:
        required.append({"code": "risk_warnings", "text": f"Risk & Quality has {len(findings)} warning(s)."})
    if result.get("resource_plan_problems"):
        required.append({"code": "no_valid_plan", "text": "The resource plan failed its checks; no timeline."})
    return required


def next_version(store: Path, lineage_id: str) -> str:
    """Return the next proposal version in an explicit run lineage.

    Customer and project names are display data, not identity: unrelated work
    with the same names must not share a version sequence.
    """
    earlier = [
        request
        for request in list_requests(store)
        if request.get("lineage_id", request["id"]) == lineage_id
    ]
    return str(len(earlier) + 1)


def create_request(store: Path, result: dict) -> dict:
    lineage_id = result.get("lineage_id") or result["run_id"]
    with lineage_guard(store, lineage_id):
        _reconcile_lineage_locked(store, lineage_id)
        return _create_request_locked(store, result)


def ensure_request(store: Path, result: dict) -> dict:
    """Idempotently restore a durable proposal request after an interrupted run."""
    lineage_id = result.get("lineage_id") or result["run_id"]
    with lineage_guard(store, lineage_id):
        _reconcile_lineage_locked(store, lineage_id)
        request = next(
            (item for item in _list_requests_raw(store) if item["id"] == result["run_id"]),
            None,
        )
        if request and request["status"] == "abandoned":
            request["status"] = "preparing"
            request.pop("abandoned_at", None)
            _save_request(store, request)
            _reconcile_lineage_locked(store, lineage_id)
            request = next(item for item in _list_requests_raw(store) if item["id"] == result["run_id"])
        return request or _create_request_locked(store, result)


def _create_request_locked(store: Path, result: dict) -> dict:
    """Pause a drafted proposal for the owner. Raises if there is nothing to approve."""
    proposal = result.get("proposal", {})
    if result.get("status") != "awaiting_approval" or proposal.get("status") != "draft":
        raise ApprovalError("Only a drafted proposal can be sent to approval")
    draft, pricing = proposal["draft"], result["financial"]["pricing"]
    lineage_id = result.get("lineage_id") or result["run_id"]
    previous = [
        request
        for request in _list_requests_raw(store)
        if request.get("lineage_id", request["id"]) == lineage_id
        and request["status"] == "awaiting_approval"
    ]
    supersedes = previous[-1] if previous else None
    folder = _folder(store, result["run_id"])
    folder.mkdir(parents=True, exist_ok=True)  # resume an interrupted write for this run id

    request = {
        "id": result["run_id"],
        "lineage_id": lineage_id,
        "lineage_sequence": result.get("lineage_sequence", 0),
        "parent_run_id": result.get("parent_run_id"),
        "supersedes_run_id": supersedes["id"] if supersedes else None,
        "version": draft["version"],
        "customer_name": draft["customer_name"],
        "project_name": draft["project_name"],
        "valid_until": draft["valid_until"],
        "created_at": _now(),
        # A staged request is complete on disk but cannot be approved or shown
        # until the prior pending request has been retired.
        "status": "preparing",
        "proposed": f"Proposal of {pricing['total_price']} {pricing['currency']} excluding VAT",
        "consequence": "Approval makes this version the approved proposal. Nothing is sent automatically.",
        "required_acknowledgements": required_acknowledgements(result),
        "document_sha256": _sha256(proposal["document"]),
        "document": proposal["document"],
        "dto": proposal.get("dto"),
        "deliverables": draft.get("scope_deliverables", []),
        "draft": draft,
        # Internal view. It stays in this file and never reaches the document.
        "basis": {
            "pricing": pricing,
            "risk_quality": result.get("risk_quality"),
            "assumptions": result["scope_requirements"].get("assumptions", []),
            "resource_plan_timeline": (result.get("resource_plan") or {}).get("timeline"),
            "guard_overrides": result.get("guard_overrides", []),
        },
        "decision": None,
    }
    _write(folder / "draft.md", DRAFT_BANNER + proposal["document"])
    _save_request(store, request)
    if supersedes:
        _supersede_lineage_requests(store, lineage_id, request)
    request["status"] = "awaiting_approval"
    _save_request(store, request)
    return request


def _supersede_lineage_requests(store: Path, lineage_id: str, replacement: dict) -> None:
    """Retire prior pending proposals only after the replacement is staged.

    Approved and needs_revision records remain historical with their original
    status. Approved documents and decisions are never invalidated here.
    """
    for previous in _list_requests_raw(store):
        if (
            previous["id"] == replacement["id"]
            or previous.get("lineage_id", previous["id"]) != lineage_id
            or previous["status"] != "awaiting_approval"
        ):
            continue

        _append_supersede_audit(store, previous, replacement)
        previous_status = previous["status"]
        superseded_at = _now()
        previous.update(
            status="superseded",
            superseded_from_status=previous_status,
            superseded_by=replacement["id"],
            superseded_at=superseded_at,
        )
        _save_request(store, previous)


def _append_supersede_audit(store: Path, previous: dict, replacement: dict) -> None:
    if _has_supersede_audit(store, previous["id"], replacement["id"]):
        return
    record = {
        "at": _now(),
        "by": "system",
        "decision": "supersede",
        "comment": "A replacement proposal is ready.",
        "accepted": [],
        "proposal_id": previous["id"],
        "version": previous["version"],
        "document_sha256": previous["document_sha256"],
        "valid_until": previous["valid_until"],
        "superseded_by": replacement["id"],
    }
    _append_audit(store, record)


def _has_supersede_audit(store: Path, proposal_id: str, replacement_id: str) -> bool:
    for record in _audit_records(store):
        if (
            record.get("decision") == "supersede"
            and record.get("proposal_id") == proposal_id
            and record.get("superseded_by") == replacement_id
        ):
            return True
    return False


def _list_requests_raw(store) -> list[dict]:
    if isinstance(store, PgRequestStore):
        bodies = store.list_bodies()
    else:
        files = store.glob("*/request.json") if store.exists() else []
        bodies = [json.loads(path.read_text(encoding="utf-8")) for path in files]
    return sorted(bodies, key=lambda request: (request.get("lineage_sequence", 0), request["created_at"]))


def list_requests(store: Path) -> list[dict]:
    """List externally visible proposals, omitting uncommitted lifecycle records."""
    reconcile_all_lineages(store)
    return [
        request
        for request in _list_requests_raw(store)
        if request["status"] not in {"preparing", "abandoned"}
    ]


def has_lineage_requests(store: Path, lineage_id: str) -> bool:
    """Check for any approval history without reconciling or mutating it."""
    return any(
        request.get("lineage_id", request["id"]) == lineage_id
        for request in _list_requests_raw(store)
    )


def _reconcile_lineage_locked(store: Path, lineage_id: str) -> None:
    requests = [
        request
        for request in _list_requests_raw(store)
        if request.get("lineage_id", request["id"]) == lineage_id
    ]
    for staged in (r for r in requests if r["status"] == "preparing"):
        previous = next((r for r in requests if r["id"] == staged.get("supersedes_run_id")), None)
        if staged.get("supersedes_run_id") and previous is None:
            staged.update(status="abandoned", abandoned_at=_now())
            _save_request(store, staged)
            continue
        if previous and staged.get("supersedes_run_id"):
            _append_supersede_audit(store, previous, staged)
            if previous["status"] == "awaiting_approval":
                previous.update(
                    status="superseded",
                    superseded_from_status="awaiting_approval",
                    superseded_by=staged["id"],
                    superseded_at=_now(),
                )
                _save_request(store, previous)
        staged["status"] = "awaiting_approval"
        _save_request(store, staged)
        requests = [staged if item["id"] == staged["id"] else item for item in requests]
        if previous:
            previous["status"] = "superseded"
            previous["superseded_by"] = staged["id"]

    pending = [request for request in requests if request["status"] == "awaiting_approval"]
    if len(pending) > 1:
        replacement = pending[-1]
        _supersede_lineage_requests(store, lineage_id, replacement)


def reconcile_all_lineages(store: Path) -> None:
    """Recover interrupted file-based replacements before serving reads or decisions."""
    grouped: dict[str, list[dict]] = {}
    for request in _list_requests_raw(store):
        lineage_id = request.get("lineage_id", request["id"])
        grouped.setdefault(lineage_id, []).append(request)
    for lineage_id, requests in grouped.items():
        pending_count = sum(request["status"] == "awaiting_approval" for request in requests)
        if pending_count <= 1 and not any(request["status"] == "preparing" for request in requests):
            continue
        with lineage_guard(store, lineage_id):
            _reconcile_lineage_locked(store, lineage_id)


def reconcile_lineage(store: Path, lineage_id: str) -> None:
    with lineage_guard(store, lineage_id):
        _reconcile_lineage_locked(store, lineage_id)


def find_request(store: Path, id_prefix: str) -> dict:
    matches = [r for r in list_requests(store) if id_prefix and r["id"].startswith(id_prefix)]
    if len(matches) != 1:
        raise ApprovalError(f"{len(matches)} proposals match {id_prefix!r}")
    return matches[0]


def decide(
    store: Path,
    id_prefix: str,
    decision: str,
    by: str,
    comment: str = "",
    accepted: tuple[str, ...] = (),
    today: date | None = None,
    valid_until: str = "",
) -> dict:
    """Record a decision under the same lineage lock used for superseding."""
    request = find_request(store, id_prefix)
    lineage_id = request.get("lineage_id") or request["id"]
    with lineage_guard(store, lineage_id):
        _reconcile_lineage_locked(store, lineage_id)
        return _decide_locked(
            store, id_prefix, decision, by, comment, accepted, today=today, valid_until=valid_until
        )


def _decide_locked(
    store: Path,
    id_prefix: str,
    decision: str,
    by: str,
    comment: str = "",
    accepted: tuple[str, ...] = (),
    today: date | None = None,
    valid_until: str = "",
) -> dict:
    """Record the owner's decision. Returns the updated request."""
    if decision not in DECISIONS:
        raise ApprovalError(f"Unknown decision {decision!r}")
    request = find_request(store, id_prefix)
    folder = _folder(store, request["id"])
    comment, by = comment.strip(), by.strip()
    if not by:
        raise ApprovalError("Who is deciding? Give a name")
    if request["status"] != "awaiting_approval":
        raise ApprovalError(f"Already decided: {request['status']}")

    document, document_sha256 = request["document"], request["document_sha256"]
    if decision == "approve":
        required = [item["code"] for item in request["required_acknowledgements"]]
        if missing := [code for code in required if code not in accepted]:
            raise ApprovalError("Accept each of these explicitly: " + ", ".join(missing))
        if required and not comment:
            raise ApprovalError("A justification is required (--comment)")
        try:
            until = date.fromisoformat(valid_until or request["valid_until"])
        except ValueError:
            raise ApprovalError("--valid-until must be YYYY-MM-DD") from None
        if (today or date.today()) > until:
            raise ApprovalError("The proposal has expired. Price, capacity and delivery must be reassessed")
        draft = (folder / "draft.md").read_text(encoding="utf-8")
        if draft != DRAFT_BANNER + request["document"] or _sha256(request["document"]) != request["document_sha256"]:
            raise ApprovalError("The draft has been changed since it was made. Run the chain again")
        if until.isoformat() != request["valid_until"]:
            # Chosen per proposal at approval: render the approved document with it.
            dto = {**request["dto"], "valid_until": until.isoformat()}
            document = render({**request["draft"], "scope_deliverables": request["deliverables"]}, dto)
            document_sha256 = _sha256(document)
            request.update(dto=dto, valid_until=until.isoformat())
    elif not comment:
        raise ApprovalError("Say why (--comment)")

    record = {
        "at": _now(),
        "by": by,
        "decision": decision,
        "comment": comment,
        "accepted": sorted(accepted) if decision == "approve" else [],
        "proposal_id": request["id"],
        "version": request["version"],
        "document_sha256": document_sha256,
        "valid_until": request["valid_until"],
    }
    # The log first: a decision must never take effect without being recorded.
    _append_audit(store, record)
    if decision == "approve":
        _write(folder / "approved.md", document)
    request.update(status=DECISIONS[decision], decision=record)
    _save_request(store, request)
    return request


def is_approval_valid(store: Path, id_prefix: str) -> bool:
    """False as soon as the approved document differs from what was approved."""
    request = find_request(store, id_prefix)
    lineage_id = request.get("lineage_id") or request["id"]
    with lineage_guard(store, lineage_id):
        _reconcile_lineage_locked(store, lineage_id)
        request = find_request(store, id_prefix)
        return _is_approval_valid_locked(store, request)


def _is_approval_valid_locked(store: Path, request: dict) -> bool:
    approved = _folder(store, request["id"]) / "approved.md"
    return (
        request["status"] == "approved"
        and approved.exists()
        and _sha256(approved.read_text(encoding="utf-8")) == request["decision"]["document_sha256"]
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _folder(store, request_id: str) -> Path:
    return store.folder(request_id) if isinstance(store, PgRequestStore) else store / request_id


def _save_request(store, request: dict) -> None:
    if isinstance(store, PgRequestStore):
        store.save(request)
        return
    _write(store / request["id"] / "request.json", json.dumps(request, indent=2, ensure_ascii=False))


def _append_audit(store, record: dict) -> None:
    if isinstance(store, PgRequestStore):
        store.append_audit(record)
        return
    with (store / "audit.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")


def _audit_records(store) -> list[dict]:
    if isinstance(store, PgRequestStore):
        return store.audit_records()
    path = store / "audit.jsonl"
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records

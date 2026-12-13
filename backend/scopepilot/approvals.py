"""The owner's approval of a proposal draft (docs/05 chapters 6, 8 and 9).

File based, for one local user (ADR-055). One folder per proposal:

    request.json   what is proposed, on what basis, and its current status
    draft.md       the draft, marked as not approved
    approved.md    written only when the owner approves

and one append-only audit.jsonl for all decisions. Statuses follow
diagrams/task-status.mmd: awaiting_approval, then approved or needs_revision.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

from .proposal import render

DRAFT_BANNER = "> **DRAFT – not approved. Do not send.**\n\n"
DECISIONS = {"approve": "approved", "reject": "needs_revision", "request_changes": "needs_revision"}


class ApprovalError(RuntimeError):
    """The decision is not allowed. Safe to print."""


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
    if review := result.get("ui_hours_review"):
        text = f"The UI merge removed {review['removed_hours']} h of estimated work."
        if "price_without_merge" in review:
            text += f" Without the merge the price would be {review['price_without_merge']} {pricing['currency']}."
        required.append({"code": "ui_hours_removed", "text": text})
    if result.get("resource_plan_problems"):
        required.append({"code": "no_valid_plan", "text": "The resource plan failed its checks; no timeline."})
    return required


def next_version(store: Path, customer_name: str, project_name: str) -> str:
    earlier = [r for r in list_requests(store) if (r["customer_name"], r["project_name"]) == (customer_name, project_name)]
    return str(len(earlier) + 1)


def create_request(store: Path, result: dict) -> dict:
    """Pause a drafted proposal for the owner. Raises if there is nothing to approve."""
    proposal = result.get("proposal", {})
    if result.get("status") != "awaiting_approval" or proposal.get("status") != "draft":
        raise ApprovalError("Only a drafted proposal can be sent to approval")
    draft, pricing = proposal["draft"], result["financial"]["pricing"]
    folder = store / result["run_id"]
    folder.mkdir(parents=True)  # never overwrite an earlier request

    request = {
        "id": result["run_id"],
        "version": draft["version"],
        "customer_name": draft["customer_name"],
        "project_name": draft["project_name"],
        "valid_until": draft["valid_until"],
        "created_at": _now(),
        "status": "awaiting_approval",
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
            "ui_hours_review": result.get("ui_hours_review"),
        },
        "decision": None,
    }
    _write(folder / "draft.md", DRAFT_BANNER + proposal["document"])
    _write(folder / "request.json", json.dumps(request, indent=2, ensure_ascii=False))
    return request


def list_requests(store: Path) -> list[dict]:
    files = store.glob("*/request.json") if store.exists() else []
    return sorted((json.loads(path.read_text(encoding="utf-8")) for path in files), key=lambda r: r["created_at"])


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
    """Record the owner's decision. Returns the updated request."""
    if decision not in DECISIONS:
        raise ApprovalError(f"Unknown decision {decision!r}")
    request = find_request(store, id_prefix)
    folder = store / request["id"]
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
    with (store / "audit.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")
    if decision == "approve":
        _write(folder / "approved.md", document)
    request.update(status=DECISIONS[decision], decision=record)
    _write(folder / "request.json", json.dumps(request, indent=2, ensure_ascii=False))
    return request


def is_approval_valid(store: Path, id_prefix: str) -> bool:
    """False as soon as the approved document differs from what was approved."""
    request = find_request(store, id_prefix)
    approved = store / request["id"] / "approved.md"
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

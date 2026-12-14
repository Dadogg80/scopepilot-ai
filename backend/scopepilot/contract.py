"""The contract draft: deterministic, no LLM, only for an approved proposal.

Filled from the approved proposal's DTO and the company profile. It is saved next
to the approval and never sent.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import approvals, mockdata
from .proposal import TEMPLATE_DIR, bullets, team_rows


def payment_schedule(total: str, milestones: list[dict]) -> list[tuple[str, int, Decimal]]:
    """Amounts that sum exactly to the total; the last payment takes the rounding."""
    if sum(item["pct"] for item in milestones) != 100:
        raise approvals.ApprovalError("The payment percentages must sum to 100")
    amount = Decimal(total)
    rows, paid = [], Decimal(0)
    for number, item in enumerate(milestones, 1):
        part = (
            amount - paid
            if number == len(milestones)
            else (amount * item["pct"] / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        paid += part
        rows.append((item["trigger"], item["pct"], part))
    return rows


def create_contract(store: Path, id_prefix: str, customer_org_no: str = "", customer_address: str = "") -> Path:
    request = approvals.find_request(store, id_prefix)
    with approvals.lineage_guard(store, request.get("lineage_id") or request["id"]):
        approvals._reconcile_lineage_locked(store, request.get("lineage_id") or request["id"])
        return _create_contract_locked(store, id_prefix, customer_org_no, customer_address)


def contract_draft_path(store: Path, run_id: str) -> Path:
    return store / run_id / "contract-draft.md"


def read_contract(store: Path, request: dict) -> str | None:
    """Read an existing draft without rendering, saving, or reapproving it."""
    run_id = request["id"]
    with approvals.lineage_guard(store, request.get("lineage_id") or run_id):
        current = approvals.find_request(store, run_id)
        if not approvals._is_approval_valid_locked(store, current):
            raise approvals.ApprovalError("A contract is available only for an approved, unchanged proposal")
        try:
            return contract_draft_path(store, run_id).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None


def _create_contract_locked(store: Path, id_prefix: str, customer_org_no: str, customer_address: str) -> Path:
    request = approvals.find_request(store, id_prefix)
    if not approvals._is_approval_valid_locked(store, request):
        raise approvals.ApprovalError("A contract is made only for an approved, unchanged proposal")
    dto = request["dto"]
    terms = mockdata.company_profile()["contract_terms"]
    payment = dto["payment_terms"]
    values = {
        **dto["company"],
        **terms,
        "project_name": dto["project_name"],
        "project_id": dto["project_id"],
        "customer_name": dto["customer_name"],
        "customer_org_no": customer_org_no or "[to be completed]",
        "customer_address": customer_address or "[to be completed]",
        "currency": dto["price"]["currency"],
        "total_price": dto["price"]["total_price"],
        "vat_clause": dto["vat_note"],
        "payment_days": payment["payment_days"],
        "customer_obligations": bullets(dto["customer_obligations"]),
        "scope": bullets(request["deliverables"]),
        "exclusions": bullets(dto["exclusions"]),
        "start_date": dto["timeline"]["start_date"] or "[to be agreed]",
        "end_date": dto["timeline"]["end_date"] or "[to be agreed]",
        "payment_rows": "\n".join(
            f"| {trigger} | {pct} % | {amount} |"
            for trigger, pct, amount in payment_schedule(dto["price"]["total_price"], payment["milestones"])
        ),
        "team_rows": team_rows(dto["team"]),
    }
    template = (TEMPLATE_DIR / "contract-template.md").read_text(encoding="utf-8")
    template = re.sub(r"<!--.*?-->\s*", "", template, flags=re.DOTALL)  # notes for maintainers only
    text = re.sub(r"\{\{(\w+)\}\}", lambda match: str(values[match[1]]), template)
    path = contract_draft_path(store, request["id"])
    approvals._write(path, text)
    return path

from datetime import date
from decimal import Decimal

import pytest

from scopepilot import approvals
from scopepilot.contract import create_contract, payment_schedule
from scopepilot.proposal import check_draft

from test_approvals import result
from test_proposal import PRICING, draft, dto


def drafted(store):
    built = dto()
    document, _ = check_draft(draft(timeline="Preliminary."), built, PRICING)
    given = result()
    given["proposal"] = {"status": "draft", "document": document, "dto": built, "draft": {
        **draft(), "version": "1", "customer_name": "C", "project_name": "P", "valid_until": built["valid_until"]}}
    return approvals.create_request(store, given)


def test_payments_sum_to_the_total():
    rows = payment_schedule("100.01", [{"trigger": t, "pct": p} for t, p in (("a", 40), ("b", 30), ("c", 30))])
    assert sum(amount for _, _, amount in rows) == Decimal("100.01")


def test_a_contract_needs_an_approved_proposal(tmp_path):
    drafted(tmp_path)
    with pytest.raises(approvals.ApprovalError, match="approved"):
        create_contract(tmp_path, "abc")


def test_the_contract_is_filled_from_the_approved_dto(tmp_path):
    drafted(tmp_path)
    approvals.decide(tmp_path, "abc", "approve", "Ivo", today=date(2026, 12, 14), valid_until="2027-01-31")

    approved = (tmp_path / "abc12345" / "approved.md").read_text()
    assert "Valid until: 2027-01-31" in approved and approvals.is_approval_valid(tmp_path, "abc")
    text = create_contract(tmp_path, "abc").read_text()
    assert "<!--" not in text and "\n\n**Customer:**" in text
    assert "requires legal review" in text and "4048.50" in text and "{{" not in text
    assert not any(word in text.lower() for word in ("margin", "hourly", "2309.56"))


def test_replacement_preserves_approved_proposal_and_contract_access(tmp_path):
    request = drafted(tmp_path)
    approvals.decide(tmp_path, "abc", "approve", "Ivo", today=date(2026, 12, 14))
    replacement = result(run_id="replacement")
    replacement["lineage_id"] = request["lineage_id"]
    replacement["lineage_sequence"] = 2
    replacement["parent_run_id"] = request["id"]
    replacement["proposal"]["draft"]["version"] = "2"
    approvals.create_request(tmp_path, replacement)

    assert (tmp_path / request["id"] / "approved.md").exists()
    assert approvals.find_request(tmp_path, "abc")["status"] == "approved"
    assert approvals.is_approval_valid(tmp_path, "abc")
    assert create_contract(tmp_path, "abc").exists()

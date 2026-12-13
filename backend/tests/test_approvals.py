import json
from datetime import date

import pytest

from scopepilot import approvals
from scopepilot.approvals import ApprovalError

TODAY = date(2026, 12, 14)


def result(status="green", below_floor=False, findings=(), run_id="abc12345"):
    return {
        "run_id": run_id,
        "status": "awaiting_approval",
        "scope_requirements": {"assumptions": []},
        "financial": {
            "pricing": {
                "status": status,
                "margin_percent": "20.00",
                "floor_price": "900.00",
                "total_price": "800.00",
                "total_cost": "640.00",
                "contribution": "160.00",
                "ip_fee": "0.00",
                "currency": "EUR",
            },
            "assessment": {"below_floor": below_floor},
        },
        "risk_quality": {"findings": [{"severity": "medium", "description": f} for f in findings]},
        "proposal": {
            "status": "draft",
            "document": "# Proposal\n",
            "draft": {"version": "1", "customer_name": "C", "project_name": "P", "valid_until": "2026-12-27"},
        },
    }


def decide(store, decision="approve", **options):
    options.setdefault("today", TODAY)
    return approvals.decide(store, "abc", decision, options.pop("by", "Ivo"), **options)


def audit(store):
    path = store / "audit.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_a_new_request_waits_and_nothing_is_final(tmp_path):
    request = approvals.create_request(tmp_path, result())

    assert request["status"] == "awaiting_approval"
    assert "DRAFT" in (tmp_path / "abc12345" / "draft.md").read_text()
    assert not (tmp_path / "abc12345" / "approved.md").exists()


def test_approval_is_recorded_with_who_when_what_and_why(tmp_path):
    approvals.create_request(tmp_path, result())
    request = decide(tmp_path, comment="Looks right")

    assert request["status"] == "approved"
    assert (tmp_path / "abc12345" / "approved.md").read_text() == "# Proposal\n"
    (record,) = audit(tmp_path)
    assert (record["by"], record["decision"], record["comment"]) == ("Ivo", "approve", "Looks right")
    assert record["at"] and record["document_sha256"]
    assert approvals.is_approval_valid(tmp_path, "abc")


def test_red_margin_floor_and_warnings_must_each_be_accepted(tmp_path):
    approvals.create_request(tmp_path, result("red", True, ["open question"]))

    with pytest.raises(ApprovalError, match="red_margin, below_floor, risk_warnings"):
        decide(tmp_path, comment="ok")
    with pytest.raises(ApprovalError, match="below_floor"):
        decide(tmp_path, comment="ok", accepted=("red_margin", "risk_warnings"))
    everything = ("red_margin", "below_floor", "risk_warnings")
    with pytest.raises(ApprovalError, match="justification"):
        decide(tmp_path, accepted=everything)
    assert audit(tmp_path) == []
    assert decide(tmp_path, comment="Strategic customer", accepted=everything)["status"] == "approved"


@pytest.mark.parametrize("decision", ["reject", "request_changes"])
def test_reject_and_changes_need_a_reason_and_release_nothing(tmp_path, decision):
    approvals.create_request(tmp_path, result())

    with pytest.raises(ApprovalError, match="why"):
        decide(tmp_path, decision)
    assert decide(tmp_path, decision, comment="Too dear")["status"] == "needs_revision"
    assert not (tmp_path / "abc12345" / "approved.md").exists()
    with pytest.raises(ApprovalError, match="Already decided"):
        decide(tmp_path, comment="changed my mind")


def test_expired_and_edited_drafts_cannot_be_approved(tmp_path):
    approvals.create_request(tmp_path, result())

    with pytest.raises(ApprovalError, match="expired"):
        decide(tmp_path, today=date(2026, 12, 28))
    (tmp_path / "abc12345" / "draft.md").write_text("edited")
    with pytest.raises(ApprovalError, match="changed"):
        decide(tmp_path)


def test_changing_the_approved_document_voids_the_approval(tmp_path):
    approvals.create_request(tmp_path, result())
    decide(tmp_path)
    (tmp_path / "abc12345" / "approved.md").write_text("# Proposal with a new price\n")

    assert not approvals.is_approval_valid(tmp_path, "abc")


def test_only_drafts_get_a_request_and_versions_count_up(tmp_path):
    blocked = {**result(), "status": "blocked"}
    with pytest.raises(ApprovalError):
        approvals.create_request(tmp_path, blocked)
    assert approvals.next_version(tmp_path, "C", "P") == "1"
    approvals.create_request(tmp_path, result())
    assert approvals.next_version(tmp_path, "C", "P") == "2"
    assert approvals.next_version(tmp_path, "Other", "P") == "1"


def test_the_command_line(tmp_path, capsys):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import approve

    future = result()
    future["proposal"]["draft"]["valid_until"] = "2999-01-01"
    approvals.create_request(tmp_path, future)

    assert approve.main(["show", "abc"], tmp_path) == 0
    assert "INTERNAL VIEW" in capsys.readouterr().out
    assert approve.main(["reject", "abc"], tmp_path) == 1
    assert approve.main(["approve", "abc", "--by", "Ivo"], tmp_path) == 0


def test_removed_ui_hours_must_be_accepted(tmp_path):
    given = result()
    given["ui_hours_review"] = {
        "summed_hours": 60, "kept_hours": 24, "removed_hours": 36, "price_without_merge": "1200.00",
        "original_tasks": [],
    }
    request = approvals.create_request(tmp_path, given)

    (needed,) = request["required_acknowledgements"]
    assert needed["code"] == "ui_hours_removed" and "36 h" in needed["text"] and "1200.00" in needed["text"]
    with pytest.raises(ApprovalError, match="ui_hours_removed"):
        decide(tmp_path, comment="ok")
    assert decide(tmp_path, comment="duplicates", accepted=("ui_hours_removed",))["status"] == "approved"

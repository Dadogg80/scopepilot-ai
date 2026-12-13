import json
from datetime import date

import pytest

from scopepilot import approvals
from scopepilot.approvals import ApprovalError

TODAY = date(2026, 12, 14)


def result(status="green", below_floor=False, findings=(), run_id="abc12345", lineage_id=None, parent_run_id=None):
    value = {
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
    if lineage_id:
        value["lineage_id"] = lineage_id
        value["parent_run_id"] = parent_run_id
    return value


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


def test_ensure_request_resumes_partial_request_folder(tmp_path):
    partial_folder = tmp_path / "abc12345"
    partial_folder.mkdir()
    (partial_folder / "draft.md").write_text("interrupted partial write", encoding="utf-8")

    request = approvals.ensure_request(tmp_path, result())

    assert request["status"] == "awaiting_approval"
    assert json.loads((partial_folder / "request.json").read_text())["id"] == "abc12345"
    assert (partial_folder / "draft.md").read_text().startswith(approvals.DRAFT_BANNER)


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
    assert approvals.next_version(tmp_path, "lineage-a") == "1"
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    assert approvals.next_version(tmp_path, "lineage-a") == "2"
    assert approvals.next_version(tmp_path, "lineage-b") == "1"


def test_replacement_supersedes_only_prior_pending_proposal(tmp_path):
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    replacement = result(run_id="replacement", lineage_id="lineage-a", parent_run_id="abc12345")
    replacement["lineage_sequence"] = 2
    replacement["proposal"]["draft"]["version"] = "2"

    created = approvals.create_request(tmp_path, replacement)
    previous = approvals.find_request(tmp_path, "abc12345")

    assert created["version"] == "2"
    assert created["parent_run_id"] == "abc12345"
    assert created["supersedes_run_id"] == "abc12345"
    assert previous["status"] == "superseded"
    assert previous["superseded_by"] == "replacement"
    assert not approvals.is_approval_valid(tmp_path, "abc12345")
    assert [entry["decision"] for entry in audit(tmp_path)] == ["supersede"]
    with pytest.raises(ApprovalError, match="Already decided"):
        decide(tmp_path)


def test_replacement_preserves_approved_proposal_and_audit(tmp_path):
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    approved = decide(tmp_path, comment="Approved before revised input")
    replacement = result(run_id="replacement", lineage_id="lineage-a", parent_run_id="abc12345")
    replacement["lineage_sequence"] = 2
    replacement["proposal"]["draft"]["version"] = "2"

    created = approvals.create_request(tmp_path, replacement)
    previous = approvals.find_request(tmp_path, "abc12345")

    assert created["supersedes_run_id"] is None
    assert previous["status"] == "approved"
    assert previous["decision"] == approved["decision"]
    assert (tmp_path / "abc12345" / "approved.md").read_text() == "# Proposal\n"
    assert approvals.is_approval_valid(tmp_path, "abc12345")
    assert [entry["decision"] for entry in audit(tmp_path)] == ["approve"]


def test_replacement_preserves_needs_revision_status(tmp_path):
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    rejected = approvals.decide(tmp_path, "abc", "reject", "Ivo", comment="Needs changes", today=TODAY)
    replacement = result(run_id="replacement", lineage_id="lineage-a", parent_run_id="abc12345")
    replacement["lineage_sequence"] = 2

    created = approvals.create_request(tmp_path, replacement)

    assert created["supersedes_run_id"] is None
    previous = approvals.find_request(tmp_path, "abc12345")
    assert previous["status"] == "needs_revision"
    assert previous["decision"] == rejected["decision"]
    assert [entry["decision"] for entry in audit(tmp_path)] == ["reject"]


@pytest.mark.parametrize("failure_point", ["before_supersede", "after_supersede"])
def test_interrupted_replacement_reconciles_to_one_pending_proposal(tmp_path, monkeypatch, failure_point):
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    replacement = result(run_id="replacement", lineage_id="lineage-a", parent_run_id="abc12345")
    replacement["lineage_sequence"] = 2

    if failure_point == "before_supersede":
        monkeypatch.setattr(approvals, "_append_supersede_audit", lambda *args: (_ for _ in ()).throw(OSError()))
    else:
        real_write = approvals._write

        def fail_final_activation(path, text):
            if path.name == "request.json" and path.parent.name == "replacement":
                payload = json.loads(text)
                if payload["status"] == "awaiting_approval":
                    raise OSError("simulated interruption after superseding old request")
            real_write(path, text)

        monkeypatch.setattr(approvals, "_write", fail_final_activation)

    with pytest.raises(OSError):
        approvals.create_request(tmp_path, replacement)

    monkeypatch.undo()
    approvals.reconcile_all_lineages(tmp_path)
    visible = approvals.list_requests(tmp_path)
    pending = [request for request in visible if request["status"] == "awaiting_approval"]
    assert len(pending) == 1
    assert pending[0]["id"] == "replacement"
    assert approvals.find_request(tmp_path, "abc12345")["status"] == "superseded"
    assert [entry["decision"] for entry in audit(tmp_path)] == ["supersede"]


def test_same_names_in_independent_lineages_do_not_supersede_or_share_versions(tmp_path):
    approvals.create_request(tmp_path, result(lineage_id="lineage-a"))
    other = approvals.create_request(tmp_path, result(run_id="other", lineage_id="lineage-b"))

    assert other["version"] == "1"
    assert other["supersedes_run_id"] is None
    assert approvals.find_request(tmp_path, "abc12345")["status"] == "awaiting_approval"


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


import pytest

from scopepilot import orchestrator
from scopepilot.guards import apply_risk_blocking


def report(status="pass_with_warnings", blocking=False, severities=("medium",)):
    findings = [{"id": f"F-{n}", "severity": s, "description": f"{s} finding"} for n, s in enumerate(severities, 1)]
    return {"status": status, "blocking": blocking, "findings": findings}


def test_a_consistent_report_is_left_alone():
    given = report()
    assert apply_risk_blocking(given) == (given, [])


@pytest.mark.parametrize(
    "given",
    [
        report(severities=("blocking",)),
        report(status="fail", severities=("medium",)),
        report(blocking=True),
    ],
)
def test_any_sign_of_blocking_blocks(given):
    fixed, notes = apply_risk_blocking(given)
    assert (fixed["status"], fixed["blocking"]) == ("fail", True)
    assert len(notes) == 1


def run(monkeypatch, review):
    sent = {}

    def fake_call(name, content, tools=None):
        sent[name] = content
        if name == "risk-quality-agent":
            return review
        if name == "estimation-agent":
            task = {"id": "T-1", "type": "new_build", "role": "mid", "hours": 1, "low_hours": 1, "high_hours": 1}
            return {"tasks": [task]}
        return {"status": "ready", "blocking_reasons": []}

    off = ("RESOURCE_PLANNING_AGENT_NAME", "FINANCIAL_AGENT_NAME")
    monkeypatch.setattr(orchestrator, "setting", lambda name, default="": "" if name in off else default)
    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    return orchestrator.run_chain("transcript"), sent


def test_the_review_gets_the_whole_basis(monkeypatch):
    result, sent = run(monkeypatch, report())

    review_input = sent["risk-quality-agent"]
    assert set(review_input) == {"scope", "architecture", "estimate", "resource_plan", "financial"}
    assert review_input["financial"] is None and review_input["resource_plan"] is None
    assert result["status"] == "ready"
    assert result["risk_quality"]["status"] == "pass_with_warnings"


def test_a_blocking_review_stops_the_chain(monkeypatch):
    result, _ = run(monkeypatch, report("fail", True, ("blocking", "low")))

    assert result["status"] == "blocked"
    assert result["blocking_reasons"] == ["Risk & Quality: blocking finding"]

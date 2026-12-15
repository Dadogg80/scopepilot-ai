import pytest

from scopepilot import orchestrator
from scopepilot.sizing import EstimateCoverageError, UnknownComponentError


def estimate_counts(component):
    return {
        "backend_core": {"entity_count": 1, "requirement_ids": ["FR-1"]},
        "ui_view_groups": [],
        "reuse_items": [{"id": "R-1", "component_id": component, "requirement_ids": ["FR-1"]}],
    }


@pytest.mark.parametrize("second_component", ["auth-basic", "still-unknown", "lost-coverage"])
def test_unknown_catalog_component_triggers_only_one_estimation_repair(monkeypatch, four_steps, second_component):
    calls = []

    def agent(name, data):
        calls.append((name, data))
        if name == "scope-requirements-agent":
            return {"status": "ready"}
        if name == "estimation-agent":
            if "correction" not in data:
                return estimate_counts("invented-component")
            if second_component == "lost-coverage":
                reduced = estimate_counts("auth-basic")
                reduced["reuse_items"][0]["requirement_ids"] = []
                reduced["backend_core"]["requirement_ids"] = []
                return reduced
            return estimate_counts(second_component)
        return {}

    monkeypatch.setattr(orchestrator, "call_agent", agent)
    if second_component == "auth-basic":
        result = orchestrator.run_chain("synthetic meeting")
        assert result["estimation"]["totals"]["reuse_hours"] == 4
        assert result["estimation_counts"]["reuse_items"][0]["component_id"] == "auth-basic"
        assert result["executed_agents"].count("estimation-agent") == 2
    else:
        expected = EstimateCoverageError if second_component == "lost-coverage" else UnknownComponentError
        with pytest.raises(expected) as raised:
            orchestrator.run_chain("synthetic meeting")
        assert second_component not in str(raised.value)

    assert [name for name, _ in calls] == [
        "meeting-intelligence-agent", "scope-requirements-agent", "solution-architect-agent",
        "estimation-agent", "estimation-agent",
    ]
    assert "previous_estimation_counts" not in calls[-2][1]
    assert calls[-1][1]["previous_estimation_counts"]["reuse_items"][0]["component_id"] == "invented-component"


def test_repair_reaches_plan_without_pricing_an_unapproved_component(monkeypatch):
    calls = []

    def settings(name, default=""):
        return "" if name in {"FINANCIAL_AGENT_NAME", "RISK_QUALITY_AGENT_NAME"} else default

    def fake_call(name, content):
        calls.append(name)
        if name == "scope-requirements-agent":
            return {
                "status": "ready",
                "functional_requirements": [
                    {"id": "FR-1", "text": "Persist requests."},
                    {"id": "FR-2", "text": "Show the requests to staff."},
                ],
            }
        if name == "estimation-agent":
            if "correction" in content:
                assert {item["id"] for item in content["required_scope_coverage"]} == {"FR-1", "FR-2"}
                corrected = estimate_counts("auth-basic")
                corrected["reuse_items"] = []
                return corrected
            first = estimate_counts("not-in-catalog")
            first["reuse_items"][0]["requirement_ids"] = ["PHANTOM", "FR-1"]
            first["ui_view_groups"] = [{
                "id": "UI-1", "name": "Request list", "user_group": "staff",
                "complexity": "simple", "view_count": 1, "requirement_ids": ["FR-2"],
            }]
            return first
        if name == "resource-planning-agent":
            task_refs = {ref for t in content["estimate"]["tasks"] for ref in t["requirement_ids"]}
            assert task_refs == {"FR-1", "FR-2"}
            assert content["estimate"]["totals"]["reuse_hours"] == 0
        return {}

    monkeypatch.setattr(orchestrator, "setting", settings)
    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    def checked_plan(plan, estimate, start_date, result, **kwargs):
        result["resource_plan_problems"] = []
        return {}

    monkeypatch.setattr(orchestrator, "_check_plan", checked_plan)
    orchestrator.run_chain("Synthetic transcript.")
    assert calls.count("estimation-agent") == 2
    assert calls[-1] == "resource-planning-agent"


def test_catalog_repair_never_restores_an_unknown_component():
    initial = estimate_counts("unknown")
    initial["reuse_items"][0]["requirement_ids"] = ["FR-2"]
    repaired = estimate_counts("auth-basic")
    repaired["reuse_items"] = []
    assert orchestrator._restore_unaffected_work(
        initial, repaired, {"tasks": [{"requirement_ids": ["FR-1"]}]}, {"FR-2"}, {"auth-basic"}
    )["reuse_items"] == []

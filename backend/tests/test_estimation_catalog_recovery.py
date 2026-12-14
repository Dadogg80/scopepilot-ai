import pytest

from scopepilot import orchestrator
from scopepilot.sizing import UnknownComponentError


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
        with pytest.raises(UnknownComponentError, match="outside the approved catalog") as raised:
            orchestrator.run_chain("synthetic meeting")
        assert second_component not in str(raised.value)

    assert [name for name, _ in calls] == [
        "meeting-intelligence-agent", "scope-requirements-agent", "solution-architect-agent",
        "estimation-agent", "estimation-agent",
    ]
    assert "previous_estimation_counts" not in calls[-2][1]
    assert calls[-1][1]["previous_estimation_counts"]["reuse_items"][0]["component_id"] == "invented-component"

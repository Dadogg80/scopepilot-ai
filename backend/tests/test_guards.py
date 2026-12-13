import pytest

from scopepilot import orchestrator
from scopepilot.guards import apply_adr_066


def blocked(*reasons, question=None, priority="must"):
    return {
        "status": "blocked",
        "blocking_reasons": list(reasons),
        "functional_requirements": [{"id": "FR-1", "priority": priority}],
        "open_questions": [{"id": "OQ-1", "text": question, "blocking": True}] if question else [],
    }


def test_non_blocking_reasons_are_downgraded():
    scope = blocked(
        "Missing critical information about volumes and scale of users and bookings.",
        "Missing deadline or desired end date for the project.",
        "Missing budget information.",
        question="Which integrations with external systems are needed?",
    )
    corrected, overridden = apply_adr_066(scope)

    assert (corrected["status"], corrected["blocking_reasons"]) == ("ready", [])
    assert corrected["open_questions"][0]["blocking"] is False
    assert len(overridden) == 4
    assert scope["status"] == "blocked"  # the input is not changed


@pytest.mark.parametrize(
    "scope",
    [
        blocked(),
        blocked("No must-have requirements were found."),
        blocked("It is unclear what users can do with their bookings."),
        blocked("Missing budget information.", "The login method is not decided."),
        blocked("Missing budget information.", question="What should the admin page show?"),
        blocked("The functionality of the payment integration is not described."),
        blocked("Missing budget information.", priority="should"),
    ],
)
def test_real_or_unexplained_blockers_stay(scope):
    assert apply_adr_066(scope) == (scope, [])


def test_chain_continues_after_an_override(monkeypatch, four_steps):
    replies = iter([{}, blocked("Missing budget information."), {"requirement_mapping": []}, {"tasks": [{"id": "T-1", "type": "new_build", "role": "mid", "hours": 1, "low_hours": 1, "high_hours": 1}]}])
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, content: next(replies))

    result = orchestrator.run_chain("transcript")

    assert result["status"] == "ready"
    assert result["guard_overrides"] == ["Missing budget information."]
    assert "solution_architecture" in result


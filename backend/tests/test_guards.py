import pytest

from scopepilot import orchestrator
from scopepilot.guards import apply_adr_066, apply_single_ui_task, is_ui_task, ui_hours_review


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


def ui(name, hours, requirement, role="mid", kind="new_build"):
    return {
        "id": name,
        "name": name,
        "type": kind,
        "role": role,
        "requirement_ids": [requirement],
        "hours": hours,
        "low_hours": hours - 2,
        "high_hours": hours + 4,
        "basis": name,
    }


def test_ui_tasks_are_merged_and_capped():
    api = ui("API endpoints and data model", 12, "FR-1")
    design = ui("Design of the pages", 10, "FR-1", role="designer")
    estimate = {"tasks": [ui("Customer Portal UI", 24, "FR-1"), api, ui("Admin page", 18, "FR-2"), design]}

    merged, notes = apply_single_ui_task(estimate)

    task, *others = merged["tasks"]
    assert others == [api, design]
    assert (task["hours"], task["requirement_ids"]) == (24, ["FR-1", "FR-2"])
    assert task["low_hours"] <= 24 <= task["high_hours"]
    assert merged["totals"] == {"new_build_hours": 46, "reuse_hours": 0}
    assert len(notes) == 1


def test_small_ui_tasks_are_summed_without_reaching_the_cap():
    merged, _ = apply_single_ui_task({"tasks": [ui("List view", 8, "FR-1"), ui("Detail view", 8, "FR-1")]})
    (task,) = merged["tasks"]
    assert (task["hours"], task["low_hours"], task["high_hours"]) == (16, 12, 24)


def test_one_ui_task_within_the_cap_is_left_alone():
    estimate = {"tasks": [ui("Portal UI", 24, "FR-1")]}
    assert apply_single_ui_task(estimate) == (estimate, [])


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Develop Admin Page UI and Backend", True),
        ("UI Development for Customer Portal", True),
        ("Admin page", True),
        ("Backend for the admin page", False),
        ("API Endpoints and Data Model for Booking Management", False),
    ],
)
def test_which_tasks_count_as_ui(name, expected):
    assert is_ui_task(ui(name, 8, "FR-1")) is expected


@pytest.mark.parametrize("second, removed", [(8, None), (9, 9), (18, 18)])
def test_removing_more_than_a_day_needs_review(second, removed):
    original = {"tasks": [ui("Portal UI", 24, "FR-1"), ui("Admin UI", second, "FR-2")]}
    merged, _ = apply_single_ui_task(original)

    review = ui_hours_review(original, merged)

    assert (review and review["removed_hours"]) == removed
    if review:
        assert [task["name"] for task in review["original_tasks"]] == ["Portal UI", "Admin UI"]

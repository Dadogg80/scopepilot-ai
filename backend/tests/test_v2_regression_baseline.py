"""P0 owner-path regression baseline (synthetic fixtures only).

Covers the V2 acceptance gate for a genuine capacity conflict: 44 planned hours
against 37.5 available hours in one week must be reported, never silently kept.
"""

from __future__ import annotations

from datetime import date

from scopepilot.plan_checks import check_plan

MONDAY = date(2027, 1, 4)  # a Monday, so the week is five working days
FRIDAY = date(2027, 1, 8)


def _team(weekly_hours: str = "37.5") -> dict:
    return {
        "weeklyHours": weekly_hours,
        "people": [
            {
                "id": "p-synthetic-01",
                "name": "Synthetic Consultant",
                "roles": ["developer"],
                "bookings": [],
                "holidays": [],
            }
        ],
    }


def _estimate(hours: int) -> dict:
    return {
        "tasks": [{"id": "T-1", "role": "developer", "hours": hours}],
    }


def _plan(hours: int) -> dict:
    return {
        "status": "complete",
        "assignments": [
            {
                "task_id": "T-1",
                "person_id": "p-synthetic-01",
                "hours": hours,
                "start_date": MONDAY.isoformat(),
                "end_date": FRIDAY.isoformat(),
            }
        ],
        "hours_per_person": [{"person_id": "p-synthetic-01", "hours": hours}],
    }


def test_44_planned_hours_against_37_5_available_is_reported_as_overbooked():
    problems = check_plan(_plan(44), _estimate(44), _team("37.5"), MONDAY)

    overbooked = [problem for problem in problems if "overbooked" in problem]
    assert len(overbooked) == 1
    assert "44 h planned" in overbooked[0]
    assert "only 37.50 h free" in overbooked[0]
    assert "overbooked by 6.50 h" in overbooked[0]


def test_work_within_available_hours_has_no_capacity_problem():
    assert check_plan(_plan(37), _estimate(37), _team("37.5"), MONDAY) == []


def test_capacity_conflict_is_not_hidden_by_a_blocked_status():
    # A blocked plan may leave work out, but what it assigns must still fit.
    plan = _plan(44)
    plan["status"] = "blocked"

    problems = check_plan(plan, _estimate(44), _team("37.5"), MONDAY)

    assert any("overbooked by 6.50 h" in problem for problem in problems)


def test_one_hour_over_fractional_capacity_is_reported_exactly():
    problems = check_plan(_plan(38), _estimate(38), _team("37.5"), MONDAY)

    assert any("overbooked by 0.50 h" in problem for problem in problems)

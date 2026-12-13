from datetime import date

import pytest

from scopepilot import mockdata
from scopepilot.plan_checks import check_plan

TEAM = mockdata.team_availability()
START = date(2027, 1, 4)


def task(task_id, role, hours):
    return {"id": task_id, "role": role, "hours": hours}


def assign(task_id, person_id, hours, start, end):
    return {"task_id": task_id, "person_id": person_id, "hours": hours, "start_date": start, "end_date": end}


def check(assignments, tasks, status="preliminary", reported=None):
    totals = {}
    for item in assignments:
        totals[item["person_id"]] = totals.get(item["person_id"], 0) + item["hours"]
    rows = [{"person_id": key, "hours": value} for key, value in (reported or totals).items()]
    plan = {"status": status, "assignments": assignments, "hours_per_person": rows}
    return check_plan(plan, {"tasks": tasks}, TEAM, START)


# The mid developer is booked 100 % until 2027-01-22 and free from 2027-01-25.
def test_a_valid_plan_passes():
    tasks = [task("T-1", "mid", 24), task("T-2", "senior", 4)]
    plan = [
        assign("T-1", "md-01", 24, "2027-01-25", "2027-01-29"),
        assign("T-2", "sr-01", 4, "2027-01-04", "2027-01-05"),  # 50 % booked
    ]
    assert check(plan, tasks) == []


@pytest.mark.parametrize(
    "assignments, expected",
    [
        ([assign("T-1", "md-01", 24, "2027-01-18", "2027-01-22")], "fully booked"),
        ([assign("T-1", "md-01", 40, "2027-01-25", "2027-01-29")], "only 37.50 h free"),
        ([assign("T-1", "jr-01", 24, "2027-01-25", "2027-01-29")], "needs role mid"),
        ([assign("T-1", "md-01", 20, "2027-01-25", "2027-01-29")], "20 h assigned"),
        ([assign("T-1", "nobody", 24, "2027-01-25", "2027-01-29")], "unknown"),
        ([assign("T-1", "md-01", 24, "2027-01-30", "2027-02-05")], "weekend"),
    ],
)
def test_broken_plans_are_reported(assignments, expected):
    assert any(expected in problem for problem in check(assignments, [task("T-1", "mid", 24)]))


def test_overlapping_assignments_share_the_same_hours():
    tasks = [task("T-1", "mid", 30), task("T-2", "mid", 30)]
    week = ("2027-01-25", "2027-01-29")
    plan = [assign("T-1", "md-01", 30, *week), assign("T-2", "md-01", 30, *week)]
    assert any("60 h planned" in problem for problem in check(plan, tasks))


def test_hours_per_person_must_match():
    plan = [assign("T-1", "md-01", 24, "2027-01-25", "2027-01-29")]
    problems = check(plan, [task("T-1", "mid", 24)], reported={"md-01": 30})
    assert problems == ["hours_per_person does not match the sum of the assignments"]


def test_a_blocked_plan_may_leave_tasks_out():
    assert check([], [task("T-1", "mid", 24)], status="blocked") == []


def test_capacity_counts_per_week_not_per_day():
    # 4 h on one day fits in a week where the senior is 50 % booked.
    plan = [assign("T-1", "sr-01", 4, "2027-01-25", "2027-01-25")]
    assert check(plan, [task("T-1", "senior", 4)]) == []

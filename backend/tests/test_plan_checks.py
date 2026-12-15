from datetime import date

import pytest

from scopepilot import mockdata
from scopepilot import orchestrator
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


@pytest.mark.parametrize("hours, over_by", [(8, None), (10, "2.00")])
def test_one_profile_shares_capacity_across_roles_and_project_bookings(hours, over_by):
    week = ("2027-01-25", "2027-01-29")
    # Project A has 32 h this week. The caller supplies this as an 80% booking.
    # Project B requests work in the same person's second professional role.
    person = {
        "id": "synthetic-person",
        "roles": ["senior", "tester"],
        "weeklyHours": 40,
        "holidays": [],
        "bookings": [{"from": week[0], "to": week[1], "percent": 80}],
    }
    team = {"weeklyHours": 37.5, "people": [person]}
    plan = {
        "assignments": [assign("PROJ-B", person["id"], hours, *week)],
        "hours_per_person": [{"person_id": person["id"], "hours": hours}],
    }
    problems = check_plan(plan, {"tasks": [task("PROJ-B", "tester", hours)]}, team, START)
    if over_by is None:
        assert problems == []
    else:
        assert len(problems) == 1
        assert "only 8.00 h free" in problems[0]
        assert f"overbooked by {over_by} h" in problems[0]
    wrong_role = check_plan(plan, {"tasks": [task("PROJ-B", "designer", hours)]}, team, START)
    assert any("needs role designer" in problem for problem in wrong_role)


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


def overloaded_plan(end="2027-02-05", successor_start=None):
    assignments = [
        {**assign("T-1", "md-01", 44, "2027-01-25", "2027-01-29"),
         "person_name": "Synthetic developer", "role": "mid", "allocation_percent": 117, "rationale": "Work"},
    ]
    tasks = [task("T-1", "mid", 44)]
    dependencies = []
    if successor_start:
        assignments.append(
            {**assign("T-2", "sr-01", 4, successor_start, end),
             "person_name": "Synthetic reviewer", "role": "senior", "allocation_percent": 11, "rationale": "Review"}
        )
        tasks.append(task("T-2", "senior", 4))
        dependencies.append({"from_task_id": "T-1", "to_task_id": "T-2", "reason": "Review follows work"})
    return {
        "status": "preliminary",
        "assignments": assignments,
        "hours_per_person": [],
        "timeline": {"start_date": "2027-01-25", "end_date": end, "total_weeks": 2},
        "phases": [{"id": "P-1", "start_date": "2027-01-25", "end_date": end,
                    "task_ids": [item["id"] for item in tasks], "depends_on": []}],
        "dependencies": dependencies,
        "availability": [],
        "capacity_conflicts": [],
    }, {"tasks": tasks}


def test_overbooking_is_repaired_within_the_original_timeline():
    plan, estimate = overloaded_plan()
    result = {"guard_overrides": []}
    repaired = orchestrator._check_plan(plan, estimate, START, result)

    assert repaired is not None
    assert repaired["assignments"][0]["end_date"] == "2027-02-01"
    assert repaired["assignments"][0]["hours"] == 44
    assert check_plan(repaired, estimate, TEAM, START) == []
    assert repaired["timeline"]["end_date"] == "2027-02-05"
    assert any(row["week_start"] == "2027-02-01" for row in repaired["availability"])
    assert repaired["capacity_conflicts"]


def test_overbooking_can_extend_the_project_when_no_deadline_prevents_it():
    plan, estimate = overloaded_plan("2027-01-29")
    result = {"guard_overrides": []}
    repaired = orchestrator._check_plan(plan, estimate, START, result)
    assert repaired is not None
    assert repaired["assignments"][0]["end_date"] == "2027-02-01"
    assert repaired["timeline"]["end_date"] == "2027-02-01"
    assert repaired["timeline"]["total_weeks"] == 2
    assert repaired["phases"][0]["end_date"] == "2027-02-01"
    assert repaired["phases"][0]["duration_weeks"] == 2


@pytest.mark.parametrize(
    "end, successor_start",
    [("2027-01-29", None), ("2027-02-05", "2027-02-01")],
)
def test_overbooking_is_explained_when_deadline_or_dependency_prevents_repair(end, successor_start):
    plan, estimate = overloaded_plan(end, successor_start)
    if successor_start is None:
        estimate["tasks"][0]["deadline"] = end
    result = {"guard_overrides": []}
    assert orchestrator._check_plan(plan, estimate, START, result) is None
    problem = " ".join(result["resource_plan_problems"])
    assert "md-01" in problem and "6.50" in problem
    assert "2027-01-25" in problem and "2027-01-29" in problem


def test_explicit_task_deadline_is_not_extended():
    plan, estimate = overloaded_plan()
    estimate["tasks"][0]["deadline"] = "2027-01-29"
    result = {"guard_overrides": []}
    assert orchestrator._check_plan(plan, estimate, START, result) is None
    assert "overbooked by 6.50 h" in result["resource_plan_problems"][0]


def test_repair_does_not_hide_competing_work():
    plan, estimate = overloaded_plan()
    plan["assignments"].append(
        {**assign("T-2", "md-01", 10, "2027-02-01", "2027-02-02"),
         "person_name": "Synthetic developer", "role": "mid", "allocation_percent": 21, "rationale": "Other work"}
    )
    estimate["tasks"].append(task("T-2", "mid", 10))
    plan["phases"][0]["task_ids"].append("T-2")
    result = {"guard_overrides": []}
    repaired = orchestrator._check_plan(plan, estimate, START, result)
    assert repaired is not None
    assert repaired["assignments"][0]["end_date"] == "2027-02-03"


def test_chain_surfaces_capacity_conflict_and_stops_before_downstream_agents(monkeypatch):
    plan, estimate = overloaded_plan("2027-01-29")
    estimate["tasks"][0]["type"] = "new_build"
    estimate["tasks"][0]["deadline"] = "2027-01-29"
    calls = []

    def fake_call(name, content, tools=None):
        calls.append(name)
        if name == "estimation-agent":
            return estimate
        if name == "resource-planning-agent":
            return plan
        return {"status": "ready", "blocking_reasons": []}

    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    result = orchestrator.run_chain("Synthetic meeting", start_date=START)

    assert result["status"] == "blocked"
    assert len(result["blocking_reasons"]) == 1
    reason = result["blocking_reasons"][0]
    assert reason.startswith("Resource Planning: ")
    assert all(value in reason for value in ("md-01", "6.50", "2027-01-25", "2027-01-29"))
    assert "financial-agent" not in calls and "risk-quality-agent" not in calls


@pytest.mark.parametrize(
    "transcript, expected",
    [("Synthetic meeting", "ready"), ("Delivery must be complete by 2027-01-29", "blocked")],
)
def test_chain_repairs_only_when_the_transcript_has_no_unstructured_timing_constraint(monkeypatch, transcript, expected):
    plan, estimate = overloaded_plan()
    estimate["tasks"][0]["type"] = "new_build"

    def fake_call(name, content, tools=None):
        if name == "estimation-agent":
            return estimate
        if name == "resource-planning-agent":
            return plan
        return {"status": "ready", "blocking_reasons": []}

    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    monkeypatch.setattr(
        orchestrator, "setting",
        lambda name, default="": "" if name in ("FINANCIAL_AGENT_NAME", "RISK_QUALITY_AGENT_NAME") else default,
    )
    result = orchestrator.run_chain(transcript, start_date=START)
    assert result["status"] == expected
    if expected == "ready":
        assert result["resource_plan"]["assignments"][0]["end_date"] == "2027-02-01"
    else:
        assert "overbooked by 6.50 h" in result["blocking_reasons"][0]

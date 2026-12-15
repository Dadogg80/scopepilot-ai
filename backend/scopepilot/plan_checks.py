"""Deterministic checks on the Resource Planning agent's output against team.json."""

from __future__ import annotations

import copy
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

WORKING_DAYS = 5


def _qualified_roles(person: dict) -> tuple[str, ...] | list[str]:
    """Accept the shared profile shape without changing legacy single-role fixtures."""
    return person["roles"] if "roles" in person else (person["role"],)


def _weekly_capacity(person: dict, default_weekly_hours: Decimal) -> Decimal:
    return Decimal(str(person.get("weeklyHours", default_weekly_hours)))


def daily_capacity(person: dict, day: date, weekly_hours: Decimal) -> Decimal:
    """Free hours on one day, after weekends, holidays and existing bookings."""

    def covers(period: dict) -> bool:
        return date.fromisoformat(period["from"]) <= day <= date.fromisoformat(period["to"])

    if day.weekday() >= WORKING_DAYS or any(covers(holiday) for holiday in person["holidays"]):
        return Decimal(0)
    booked = sum(Decimal(booking["percent"]) for booking in person["bookings"] if covers(booking))
    return _weekly_capacity(person, weekly_hours) / WORKING_DAYS * max(Decimal(0), 100 - booked) / 100


def _capacity(person: dict, first: date, last: date, weekly_hours: Decimal) -> Decimal:
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return sum((daily_capacity(person, day, weekly_hours) for day in days), Decimal(0))


def check_plan(plan: dict, estimate: dict, team: dict, start_date: date) -> list[str]:
    """Everything that makes the plan unusable. An empty list means it holds.

    A blocked plan may leave tasks out, but what it does assign must still hold.
    """
    people = {person["id"]: person for person in team["people"]}
    tasks = {task["id"]: task for task in estimate["tasks"]}
    weekly_hours = team["weeklyHours"]
    problems: list[str] = []
    assigned: dict[str, int] = defaultdict(int)
    per_person: dict[str, int] = defaultdict(int)
    spans: dict[str, list[tuple[date, date, int]]] = defaultdict(list)

    for item in plan.get("assignments", []):
        task, person = tasks.get(item["task_id"]), people.get(item["person_id"])
        label = f"{item['task_id']} on {item['person_id']}"
        if task is None or person is None:
            problems.append(f"{label}: unknown task or person")
            continue
        assigned[task["id"]] += item["hours"]
        per_person[person["id"]] += item["hours"]
        roles = _qualified_roles(person)
        if task["role"] not in roles:
            problems.append(f"{label}: task needs role {task['role']}, person has {', '.join(roles) or 'no roles'}")
        try:
            first, last = date.fromisoformat(item["start_date"]), date.fromisoformat(item["end_date"])
        except ValueError:
            problems.append(f"{label}: invalid date")
            continue
        if not start_date <= first <= last or (last - first).days > 366:
            problems.append(f"{label}: dates {first} to {last} are outside the plan")
            continue
        for day in (first, last):
            if not daily_capacity(person, day, weekly_hours):
                problems.append(f"{label}: {day} is a weekend, holiday or fully booked day")
        # Capacity is per week (the planner's rule), so a span covers whole weeks.
        monday = first - timedelta(days=first.weekday())
        friday = last - timedelta(days=last.weekday()) + timedelta(days=WORKING_DAYS - 1)
        spans[person["id"]].append((max(monday, start_date), friday, item["hours"]))

    if plan.get("status") != "blocked":
        for task_id, task in tasks.items():
            if assigned[task_id] != task["hours"]:
                problems.append(f"{task_id}: {assigned[task_id]} h assigned, the estimate has {task['hours']} h")

    reported = {row["person_id"]: row["hours"] for row in plan.get("hours_per_person", []) if row["hours"]}
    if reported != {key: hours for key, hours in per_person.items() if hours}:
        problems.append("hours_per_person does not match the sum of the assignments")

    # Overbooking: all work that must happen inside a run of weeks has to fit in the
    # free hours of those weeks. Checking every start and end pair also covers overlaps.
    for person_id, items in spans.items():
        for first in {item[0] for item in items}:
            for last in {item[1] for item in items if item[1] >= first}:
                needed = sum(hours for start, end, hours in items if first <= start and end <= last)
                free = _capacity(people[person_id], first, last, weekly_hours)
                if needed > free:
                    name = people[person_id].get("name", person_id)
                    problems.append(
                        f"{name} ({person_id}): {needed} h planned {first} to {last}, "
                        f"only {free:.2f} h free; overbooked by {Decimal(needed) - free:.2f} h"
                    )
    return problems


def _schedule_fits(plan: dict, team: dict) -> bool:
    """Conservatively verify exact assignment windows, dependencies and phase boundaries."""
    try:
        assignments = plan["assignments"]
        phases = plan["phases"]
        dependencies = plan["dependencies"]
        timeline = plan["timeline"]
        first, last = date.fromisoformat(timeline["start_date"]), date.fromisoformat(timeline["end_date"])
        people = {person["id"]: person for person in team["people"]}
        by_task: dict[str, list[dict]] = defaultdict(list)
        by_person: dict[str, list[tuple[date, date, int]]] = defaultdict(list)
        phase_by_id = {phase["id"]: phase for phase in phases}
        if not phases or len(phase_by_id) != len(phases):
            return False
        for item in assignments:
            start, end = date.fromisoformat(item["start_date"]), date.fromisoformat(item["end_date"])
            if not first <= start <= end <= last:
                return False
            matching_phases = [phase for phase in phases if item["task_id"] in phase["task_ids"]]
            if not matching_phases or any(
                not date.fromisoformat(phase["start_date"]) <= start <= end <= date.fromisoformat(phase["end_date"])
                for phase in matching_phases
            ):
                return False
            by_task[item["task_id"]].append(item)
            by_person[item["person_id"]].append((start, end, item["hours"]))
        for phase in phases:
            for predecessor in phase["depends_on"]:
                if date.fromisoformat(phase_by_id[predecessor]["end_date"]) >= date.fromisoformat(phase["start_date"]):
                    return False
        for dependency in dependencies:
            before, after = by_task[dependency["from_task_id"]], by_task[dependency["to_task_id"]]
            if not before or not after or max(row["end_date"] for row in before) >= min(row["start_date"] for row in after):
                return False
        for person_id, items in by_person.items():
            for start in {item[0] for item in items}:
                for end in {item[1] for item in items if item[1] >= start}:
                    needed = sum(hours for a, b, hours in items if start <= a and b <= end)
                    if needed > _capacity(people[person_id], start, end, team["weeklyHours"]):
                        return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def repair_overbooking(plan: dict, estimate: dict, team: dict, start_date: date) -> dict | None:
    """Extend one assignment only when the existing schedule proves the result safe."""
    if plan.get("status") != "preliminary":
        return None
    try:
        timeline_end = date.fromisoformat(plan["timeline"]["end_date"])
        people = {person["id"]: person for person in team["people"]}
        tasks = {task["id"]: task for task in estimate["tasks"]}
        for index, item in enumerate(plan["assignments"]):
            original_end = date.fromisoformat(item["end_date"])
            last = min(start_date + timedelta(weeks=30, days=-1),
                       date.fromisoformat(item["start_date"]) + timedelta(days=366))
            for record in (plan, plan["timeline"], tasks[item["task_id"]], item):
                for key in ("deadline", "deadline_date"):
                    if record.get(key) is not None:
                        last = min(last, date.fromisoformat(record[key]))
            for phase in plan["phases"]:
                if item["task_id"] in phase["task_ids"]:
                    for key in ("deadline", "deadline_date"):
                        if phase.get(key) is not None:
                            last = min(last, date.fromisoformat(phase[key]))
            for offset in range(1, (last - original_end).days + 1):
                end = original_end + timedelta(days=offset)
                person = people[item["person_id"]]
                if not daily_capacity(person, end, team["weeklyHours"]):
                    continue
                candidate = copy.deepcopy(plan)
                changed = candidate["assignments"][index]
                changed["end_date"] = end.isoformat()
                for phase in candidate["phases"]:
                    if changed["task_id"] in phase["task_ids"] and end > date.fromisoformat(phase["end_date"]):
                        phase["end_date"] = end.isoformat()
                        days = (end - date.fromisoformat(phase["start_date"])).days + 1
                        phase["duration_weeks"] = (days + 6) // 7
                if end > timeline_end:
                    candidate["timeline"]["end_date"] = end.isoformat()
                    days = (end - date.fromisoformat(candidate["timeline"]["start_date"])).days + 1
                    candidate["timeline"]["total_weeks"] = (days + 6) // 7
                weeks = (end - (date.fromisoformat(changed["start_date"])
                                - timedelta(days=date.fromisoformat(changed["start_date"]).weekday()))).days // 7 + 1
                changed["allocation_percent"] = round(
                    100 * Decimal(changed["hours"]) / (_weekly_capacity(person, team["weeklyHours"]) * weeks)
                )
                if check_plan(candidate, estimate, team, start_date) or not _schedule_fits(candidate, team):
                    continue
                monday = original_end - timedelta(days=original_end.weekday())
                last_monday = end - timedelta(days=end.weekday())
                while monday <= last_monday:
                    week_start = monday.isoformat()
                    candidate["availability"] = [
                        row for row in candidate["availability"]
                        if (row["person_id"], row["week_start"]) != (item["person_id"], week_start)
                    ]
                    candidate["availability"].append({
                        "person_id": item["person_id"], "week_start": week_start,
                        "free_hours": float(_capacity(person, monday, monday + timedelta(days=4), team["weeklyHours"])),
                    })
                    monday += timedelta(days=7)
                conflict_ids = {row["id"] for row in candidate["capacity_conflicts"]}
                conflict_number = 1
                while f"repair-{conflict_number}" in conflict_ids:
                    conflict_number += 1
                candidate["capacity_conflicts"].append({
                    "id": f"repair-{conflict_number}", "person_id": item["person_id"],
                    "text": f"{item['task_id']} exceeded available capacity through {original_end}.",
                    "resolution": f"Extended the assignment to {end} without moving dependent work.",
                })
                return candidate
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None
    return None

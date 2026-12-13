"""Deterministic checks on the Resource Planning agent's output against team.json."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

WORKING_DAYS = 5


def daily_capacity(person: dict, day: date, weekly_hours: Decimal) -> Decimal:
    """Free hours on one day, after weekends, holidays and existing bookings."""

    def covers(period: dict) -> bool:
        return date.fromisoformat(period["from"]) <= day <= date.fromisoformat(period["to"])

    if day.weekday() >= WORKING_DAYS or any(covers(holiday) for holiday in person["holidays"]):
        return Decimal(0)
    booked = sum(Decimal(booking["percent"]) for booking in person["bookings"] if covers(booking))
    return Decimal(weekly_hours) / WORKING_DAYS * max(Decimal(0), 100 - booked) / 100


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
        if person["role"] != task["role"]:
            problems.append(f"{label}: task needs role {task['role']}, person is {person['role']}")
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
                    problems.append(f"{person_id}: {needed} h planned {first} to {last}, only {free:.2f} h free")
    return problems

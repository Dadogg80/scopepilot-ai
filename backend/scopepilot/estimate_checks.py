"""Deterministic checks on the Estimation agent's output. The model's sums are not trusted."""

from __future__ import annotations

ROLES = ("senior", "mid", "junior", "designer", "tester", "pm")
KINDS = ("new_build", "reuse")


class EstimateError(ValueError):
    """The estimate breaks a rule that cannot be repaired. Safe to print."""


def sum_tasks(tasks: list[dict]) -> tuple[list[dict], dict]:
    by_role = {role: {kind: 0 for kind in KINDS} for role in ROLES}
    for task in tasks:
        by_role[task["role"]][task["type"]] += task["hours"]
    totals_by_role = [
        {"role": role, "new_build_hours": hours["new_build"], "reuse_hours": hours["reuse"]}
        for role, hours in by_role.items()
    ]
    totals = {f"{kind}_hours": sum(hours[kind] for hours in by_role.values()) for kind in KINDS}
    return totals_by_role, totals


def check_estimate(estimate: dict, component_library: list[dict]) -> tuple[dict, list[str]]:
    """Validate the tasks and replace the sums with computed ones.

    Returns the corrected estimate and a note for each corrected sum.
    """
    library = {item["id"]: item for item in component_library}
    tasks = estimate.get("tasks")
    if not tasks:
        raise EstimateError("The estimate has no tasks")

    problems = []
    for task in tasks:
        name = task.get("id")
        if task.get("role") not in ROLES or task.get("type") not in KINDS:
            problems.append(f"{name}: unknown role or type")
            continue
        low, hours, high = task["low_hours"], task["hours"], task["high_hours"]
        if not 0 <= low <= hours <= high:
            problems.append(f"{name}: needs 0 <= low <= hours <= high, got {low}, {hours}, {high}")
        if task["type"] != "reuse":
            continue
        component = library.get(task.get("component_id"))
        if component is None:
            problems.append(f"{name}: unknown component {task.get('component_id')!r}")
        elif hours != component["integrationHoursOnReuse"]:
            problems.append(
                f"{name}: reuse of {component['id']} is {component['integrationHoursOnReuse']} h "
                f"in the library, not {hours} h"
            )
    if problems:
        raise EstimateError("Invalid estimate: " + "; ".join(problems))

    totals_by_role, totals = sum_tasks(tasks)
    corrections = []
    reported = {row["role"]: row for row in estimate.get("totals_by_role", [])}
    if reported != {row["role"]: row for row in totals_by_role}:
        corrections.append("totals_by_role did not match the tasks")
    if estimate.get("totals") != totals:
        corrections.append("totals did not match the tasks")
    return {**estimate, "totals_by_role": totals_by_role, "totals": totals}, corrections

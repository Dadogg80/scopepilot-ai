"""Hours from counts. The Estimation agent counts; only this code decides hours.

The result has the shape of the earlier estimation_result, so the steps after it
are unchanged.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

ROLES = ("senior", "mid", "junior", "designer", "tester", "pm")
KINDS = ("new_build", "reuse")
BUFFER = {"new_build_percent": 15, "reuse_percent": 5}

VIEW_BASE = {"simple": 10, "forms": 14, "rich": 20}
HOURS_PER_EXTRA_VIEW = 2
BACKEND_BASE, HOURS_PER_ENTITY = 8, 2
RULES_SIZES = {"small": 10, "medium": 14, "large": 20}
OTHER_SIZES = {"small": 6, "medium": 10, "large": 14}
OTHER_KINDS = ("integration", "scheduled_job", "notification", "import")
DESIGN_BASE, DESIGN_PER_GROUP = 4, 3
TEST_SHARE, PM_SHARE, PM_MINIMUM = Decimal("0.25"), Decimal("0.12"), 6


class EstimateError(ValueError):
    """The counts cannot be sized. Safe to print."""


class UnknownComponentError(EstimateError):
    """An estimate claims reuse of a component outside the supplied catalog."""

    def __init__(self):
        super().__init__("Estimation referenced a component outside the approved catalog.")


class EstimateCoverageError(EstimateError):
    """No price or plan may be based on an incomplete repaired estimate."""

    def __init__(self):
        super().__init__("Estimation repair left in-scope requirements without a work item.")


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


def _round(value: Decimal, rounding: str = ROUND_HALF_UP) -> int:
    return int(value.quantize(Decimal(1), rounding=rounding))


def _count(value, label: str) -> int:
    # bool is an int in Python; it is not a count.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise EstimateError(f"{label} must be a non-negative whole number, got {value!r}")
    return value


def _choose(table: dict, key, label: str):
    if key not in table:
        raise EstimateError(f"Unknown {label}: {key!r}")
    return table[key]


def size_estimate(counts: dict, component_library: list[dict]) -> dict:
    """Turn the agent's counts into tasks with hours."""
    if not isinstance(counts.get("backend_core"), dict) or "ui_view_groups" not in counts:
        raise EstimateError("The estimation agent did not return counts")
    groups = counts["ui_view_groups"]
    capabilities = counts.get("backend_capabilities", [])
    reuse_items = counts.get("reuse_items", [])
    core = counts["backend_core"]
    for label, items in (("view group", groups), ("capability", capabilities), ("reuse item", reuse_items)):
        ids = [item.get("id") for item in items]
        if len(ids) != len(set(ids)):
            raise EstimateError(f"Duplicate {label} id")

    tasks: list[dict] = []

    def add(name: str, role: str, hours: int, requirement_ids: list, basis: str, component: str | None = None):
        reuse = component is not None
        tasks.append(
            {
                "id": f"T-{len(tasks) + 1}",
                "name": name,
                "type": "reuse" if reuse else "new_build",
                "component_id": component,
                "role": role,
                "hours": hours,
                "low_hours": hours if reuse else _round(hours * Decimal("0.8"), ROUND_FLOOR),
                "high_hours": hours + 1 if reuse else _round(hours * Decimal("1.3"), ROUND_CEILING),
                "requirement_ids": list(dict.fromkeys(requirement_ids)),
                "basis": basis,
            }
        )

    for group in groups:
        views = max(1, _count(group.get("view_count"), "view_count"))
        complexity = group.get("complexity")
        hours = _choose(VIEW_BASE, complexity, "complexity") + HOURS_PER_EXTRA_VIEW * (views - 1)
        add(f"UI: {group['name']}", "mid", hours, group.get("requirement_ids", []),
            f"{complexity} view group, {views} view{'s' if views != 1 else ''}")
    ui_and_backend = lambda: sum(t["hours"] for t in tasks)  # noqa: E731

    if entities := _count(core.get("entity_count"), "entity_count"):
        add("Backend: API and data model", "mid", BACKEND_BASE + HOURS_PER_ENTITY * entities,
            core.get("requirement_ids", []), f"{entities} data entit{'y' if entities == 1 else 'ies'}")
    for item in capabilities:
        kind = item.get("kind")
        if kind != "business_rules" and kind not in OTHER_KINDS:
            raise EstimateError(f"Unknown capability kind: {kind!r}")
        table = RULES_SIZES if kind == "business_rules" else OTHER_SIZES
        add(item["name"], "mid", _choose(table, item.get("size"), "size"), item.get("requirement_ids", []),
            item.get("basis") or f"{item.get('size')} {kind}")

    built = ui_and_backend()
    everything = [r for t in tasks for r in t["requirement_ids"]]
    if groups:
        add("Design", "designer", DESIGN_BASE + DESIGN_PER_GROUP * len(groups),
            [r for g in groups for r in g.get("requirement_ids", [])], f"{len(groups)} view group(s)")
    if built:
        add("Testing and quality assurance", "tester", _round(TEST_SHARE * built), everything, "25 % of UI and backend")
        add("Project management", "pm", max(PM_MINIMUM, _round(PM_SHARE * ui_and_backend())), everything,
            "12 % of the other new work, at least 6 h")

    library = {item["id"]: item for item in component_library}
    for item in reuse_items:
        component = library.get(item.get("component_id"))
        if component is None:
            raise UnknownComponentError()
        add(f"Reuse: {component['name']}", component["integrationRole"], component["integrationHoursOnReuse"],
            item.get("requirement_ids", []), "integration hours from the component library", component["id"])

    if not tasks:
        raise EstimateError("The counts give no work to estimate")
    totals_by_role, totals = sum_tasks(tasks)
    return {
        "tasks": tasks,
        "totals_by_role": totals_by_role,
        "totals": totals,
        "buffer": dict(BUFFER),
        "assumptions": counts.get("assumptions", []),
        "open_questions": counts.get("open_questions", []),
    }

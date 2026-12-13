"""Deterministic checks on agent output."""

from __future__ import annotations

import re
from decimal import Decimal

from .estimate_checks import sum_tasks

# ADR-066: budget, volumes, deadline or end date and integrations never block.
# "users" and "bookings" only count in a quantity context, so that a gap in what
# users or bookings should do still blocks.
NON_BLOCKING = re.compile(
    r"budget|volume|number of|how many|\bscale\b|deadline|end date|delivery date|timeline|integration",
    re.IGNORECASE,
)
# A blocker that also mentions missing product scope is never overridden.
PRODUCT_SCOPE = re.compile(r"must[- ]have|functional requirement|functionality|feature", re.IGNORECASE)


def apply_adr_066(scope: dict) -> tuple[dict, list[str]]:
    """Downgrade "blocked" to "ready" when nothing in it may block.

    Returns the (possibly corrected) scope and the blockers that were overridden.
    """
    if scope.get("status") != "blocked":
        return scope, []

    questions = scope.get("open_questions", [])
    blockers = list(scope.get("blocking_reasons", []))
    blockers += [question["text"] for question in questions if question.get("blocking")]
    has_must = any(item.get("priority") == "must" for item in scope.get("functional_requirements", []))

    # Fail closed: an unexplained block or a scope without must-haves stays blocked.
    if not blockers or not has_must:
        return scope, []
    if not all(NON_BLOCKING.search(text) and not PRODUCT_SCOPE.search(text) for text in blockers):
        return scope, []

    corrected = {
        **scope,
        "status": "ready",
        "blocking_reasons": [],
        "open_questions": [{**question, "blocking": False} for question in questions],
    }
    return corrected, blockers


# The Estimation agent is told to make one UI task but does not reliably do so.
# A task that says UI is one, also as "UI and backend". One that only names a page or
# view is not when it is about the backend.
UI_WORDS = re.compile(r"\bui\b|user interface|front[- ]?end", re.IGNORECASE)
VIEW_WORDS = re.compile(r"screens?\b|views?\b|pages?\b", re.IGNORECASE)
NOT_UI_TASK = re.compile(r"\bapi\b|database|data model|deploy", re.IGNORECASE)
BACKEND = re.compile(r"back[- ]?end", re.IGNORECASE)
MAX_UI_HOURS = 24  # The upper end for a small project in the agent's sizing rule.
# The merge cannot tell duplicated work from different work. Removing more than a
# working day must be seen and accepted by the owner.
UI_REVIEW_THRESHOLD_HOURS = 8


def is_ui_task(task: dict) -> bool:
    name = task.get("name", "")
    if task["type"] != "new_build" or task["role"] != "mid" or NOT_UI_TASK.search(name):
        return False
    return bool(UI_WORDS.search(name)) or bool(VIEW_WORDS.search(name) and not BACKEND.search(name))


def apply_single_ui_task(estimate: dict) -> tuple[dict, list[str]]:
    """Merge the new_build UI tasks into one of at most MAX_UI_HOURS and recompute the totals.

    Returns the (possibly corrected) estimate and a note on what was overridden.
    Expects an estimate that has passed check_estimate.
    """
    ui_tasks = [task for task in estimate["tasks"] if is_ui_task(task)]
    summed = sum(task["hours"] for task in ui_tasks)
    if not ui_tasks or (len(ui_tasks) == 1 and summed <= MAX_UI_HOURS):
        return estimate, []

    hours = min(summed, MAX_UI_HOURS)
    scale = hours / summed
    merged = {
        **ui_tasks[0],
        "name": "UI development" if len(ui_tasks) > 1 else ui_tasks[0]["name"],
        "requirement_ids": list(dict.fromkeys(r for task in ui_tasks for r in task.get("requirement_ids", []))),
        "hours": hours,
        "low_hours": min(hours, round(sum(task["low_hours"] for task in ui_tasks) * scale)),
        "high_hours": max(hours, round(sum(task["high_hours"] for task in ui_tasks) * scale)),
        "basis": " ".join(task.get("basis", "") for task in ui_tasks).strip(),
    }
    tasks = []
    for task in estimate["tasks"]:
        if task is ui_tasks[0]:
            tasks.append(merged)
        elif task not in ui_tasks:
            tasks.append(task)

    totals_by_role, totals = sum_tasks(tasks)
    note = f"UI tasks: {len(ui_tasks)} with {summed} h in total became one task of {hours} h"
    return {**estimate, "tasks": tasks, "totals_by_role": totals_by_role, "totals": totals}, [note]


def apply_financial_flags(assessment: dict, pricing: dict) -> tuple[dict, list[str]]:
    """Set the approval flags from the calculator's result, whatever the agent wrote."""
    flags = {
        "margin_status": pricing["status"],
        "approval_required": pricing["status"] != "green",
        "below_floor": Decimal(pricing["total_price"]) < Decimal(pricing["floor_price"]),
    }
    notes = [
        f"Financial assessment: {name} corrected to {value}"
        for name, value in flags.items()
        if name in assessment and assessment[name] != value
    ]
    return {**assessment, **flags}, notes


def apply_risk_blocking(report: dict) -> tuple[dict, list[str]]:
    """Block if the report says so in any way. Never unblocks."""
    blocked = (
        bool(report.get("blocking"))
        or report.get("status") == "fail"
        or any(finding.get("severity") == "blocking" for finding in report.get("findings", []))
    )
    if not blocked or (report.get("status") == "fail" and report.get("blocking")):
        return report, []
    return {**report, "status": "fail", "blocking": True}, ["Risk & Quality: report corrected to fail and blocking"]


def ui_hours_review(original: dict, merged: dict) -> dict | None:
    """What the UI merge took away, when that is enough to need the owner's eyes."""
    before = [task for task in original["tasks"] if is_ui_task(task)]
    summed = sum(task["hours"] for task in before)
    kept = sum(task["hours"] for task in merged["tasks"] if is_ui_task(task))
    if summed - kept <= UI_REVIEW_THRESHOLD_HOURS:
        return None
    fields = ("name", "hours", "requirement_ids", "basis")
    return {
        "summed_hours": summed,
        "kept_hours": kept,
        "removed_hours": summed - kept,
        "original_tasks": [{field: task.get(field) for field in fields} for task in before],
    }

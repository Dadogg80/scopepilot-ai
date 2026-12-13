"""Deterministic checks on agent output."""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal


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


# Work the customer defers ("evaluate version 2 after the MVP") is not part of this estimate.
DEFERRED = re.compile(
    r"\b(version|v)\s?2\b|\bphase\s?(2|two)\b|\b(second|later|next|future) (phase|version|release)\b|\bpost[- ]?(MVP|PoC)\b"
    r"|\b(evaluate|consider|revisit|assess|review|plan)\b[^.]*\bafter\b[^.]*\b(MVP|PoC)\b",
    re.IGNORECASE,
)


def move_deferred_requirements(scope: dict) -> tuple[dict, list[str]]:
    """Move functional requirements about later phases to out_of_scope, where the agent is told to put them."""
    kept, moved = [], []
    for item in scope.get("functional_requirements", []):
        (moved if DEFERRED.search(item.get("text", "")) else kept).append(item)
    if not moved:
        return scope, []

    out_of_scope = list(scope.get("out_of_scope", []))
    taken = {entry.get("id") for entry in out_of_scope}
    notes = []
    for item in moved:
        number = len(out_of_scope) + 1
        while f"OOS-{number}" in taken:
            number += 1
        taken.add(f"OOS-{number}")
        out_of_scope.append(
            {
                "id": f"OOS-{number}",
                "text": f"Deferred to a later phase: {item['text']}",
                "source_item_ids": item.get("source_item_ids", []),
                "source_quotes": item.get("source_quotes", []),
            }
        )
        notes.append(f"Scope: {item.get('id')} is about a later phase and was moved to out of scope")
    return {**scope, "functional_requirements": kept, "out_of_scope": out_of_scope}, notes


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


SIZE_ORDER = {"small": 0, "medium": 1, "large": 2}
# The agent is told to report at most one of these. Other kinds are separate work.
ONE_PER_PROJECT = ("business_rules", "notification")


def normalise_counts(counts: dict) -> tuple[dict, list[str]]:
    """Count each data entity once and keep one business_rules and one notification capability (the largest)."""
    notes: list[str] = []
    core = counts.get("backend_core")
    if isinstance(core, dict) and core.get("entities"):
        unique = {str(e.get("name", e) if isinstance(e, dict) else e).strip().lower(): e for e in core["entities"]}
        entities = list(unique.values())
        if core.get("entity_count") != len(entities):
            notes.append(f"Entities: {core.get('entity_count')} counted, {len(entities)} distinct")
        counts = {**counts, "backend_core": {**core, "entities": entities, "entity_count": len(entities)}}

    kept: dict = {}
    for number, item in enumerate(counts.get("backend_capabilities", [])):
        kind = item.get("kind")
        if kind not in ONE_PER_PROJECT:
            kept[number] = item
            continue
        if kind not in kept:
            kept[kind] = item
            continue
        other = kept[kind]
        larger = item if SIZE_ORDER.get(item.get("size"), -1) > SIZE_ORDER.get(other.get("size"), -1) else other
        requirements = list(dict.fromkeys(other.get("requirement_ids", []) + item.get("requirement_ids", [])))
        kept[kind] = {**larger, "requirement_ids": requirements}
        notes.append(f"Capabilities: {other.get('name')!r} and {item.get('name')!r} are both {kind}; one kept")
    if "backend_capabilities" in counts:
        counts = {**counts, "backend_capabilities": list(kept.values())}
    return counts, notes


def normalise_plan(plan: dict) -> tuple[dict, list[str]]:
    """Move weekend dates to weekdays and recompute hours_per_person from the assignments."""
    notes: list[str] = []

    def weekday(value, step: int):
        try:
            day = date.fromisoformat(value)
        except (TypeError, ValueError):
            return value  # check_plan reports it
        while day.weekday() >= 5:
            day += timedelta(days=step)
        return day.isoformat()

    assignments, totals = [], {}
    for item in plan.get("assignments", []):
        start, end = weekday(item.get("start_date"), 1), weekday(item.get("end_date"), -1)
        if start and end and start > end:  # both on one weekend
            end = start
        if (start, end) != (item.get("start_date"), item.get("end_date")):
            notes.append(f"Resource plan: {item.get('task_id')} moved off a weekend")
        assignments.append({**item, "start_date": start, "end_date": end})
        row = totals.setdefault(
            item["person_id"],
            {key: item.get(key) for key in ("person_id", "person_name", "role")} | {"hours": 0},
        )
        row["hours"] += item["hours"]

    reported = {r["person_id"]: r["hours"] for r in plan.get("hours_per_person", []) if r["hours"]}
    if reported != {key: row["hours"] for key, row in totals.items() if row["hours"]}:
        notes.append("Resource plan: hours_per_person recomputed from the assignments")
    return {**plan, "assignments": assignments, "hours_per_person": list(totals.values())}, notes

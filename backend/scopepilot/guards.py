"""Deterministic checks on agent output."""

from __future__ import annotations

import re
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

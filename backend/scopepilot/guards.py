"""Deterministic checks on agent output."""

from __future__ import annotations

import re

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

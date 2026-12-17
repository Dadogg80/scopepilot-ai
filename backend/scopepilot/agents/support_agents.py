"""Read-only calls to two existing Foundry agents: team-resource and technical-knowledge.

Both agents are already deployed (see docs/12-Foundry-Agent-QA.md). These calls reuse them as
they are, with no new versions, no tools and no writes. Their replies are returned as the
agent's JSON object; nothing from a reply is saved or acted on here. Off unless
V2_SUPPORT_AGENTS=true.
"""

from __future__ import annotations

import os

from .foundry_client import call_agent

TEAM_AGENT = "team-resource-agent"
KNOWLEDGE_AGENT = "technical-knowledge-agent"


class SupportAgentsDisabled(Exception):
    """The support agents are switched off for this environment."""


def enabled(environ=os.environ) -> bool:
    return environ.get("V2_SUPPORT_AGENTS", "").strip().lower() == "true"


def _require_enabled() -> None:
    if not enabled():
        raise SupportAgentsDisabled("Support agents are disabled")


def team_overview(payload: dict) -> dict:
    """Competence and availability overview from registered team data. Read-only."""
    _require_enabled()
    return call_agent(TEAM_AGENT, {"request": "overview", "data": payload})


def technical_answer(question: str) -> dict:
    """Answer a technical question from the knowledge agent. Read-only."""
    _require_enabled()
    return call_agent(KNOWLEDGE_AGENT, {"request": "answer", "question": question})

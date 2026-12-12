"""First version of the orchestrator: Meeting Intelligence, then Scope & Requirements."""

from __future__ import annotations

from uuid import uuid4

from . import telemetry
from .agents.foundry_client import AgentError, call_agent, setting


def run_chain(transcript: str) -> dict:
    run_id = str(uuid4())
    with telemetry.span("scopepilot.run_chain", {"run.id": run_id}) as current:
        result = {"run_id": run_id, **_run_steps(transcript)}
        current.set_attribute("chain.status", result["status"])
        current.set_attribute("chain.blocking_reasons_count", len(result["blocking_reasons"]))
        return result


def _run_steps(transcript: str) -> dict:
    meeting = call_agent(setting("MEETING_AGENT_NAME", "meeting-intelligence-agent"), transcript)
    scope = call_agent(setting("SCOPE_AGENT_NAME", "scope-requirements-agent"), meeting)

    status = scope.get("status")
    if status not in ("ready", "blocked"):
        raise AgentError(f"The scope agent returned an unknown status: {status!r}")

    result = {
        "status": status,
        "blocking_reasons": scope.get("blocking_reasons", []),
        "meeting_intelligence": meeting,
        "scope_requirements": scope,
    }
    if status == "blocked":
        return result  # No later agent may run on a blocked scope.

    # Solution Architect, Estimation and Resource Planning are added here.
    return result

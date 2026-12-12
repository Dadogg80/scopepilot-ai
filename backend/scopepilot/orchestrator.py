"""The orchestrator: Meeting Intelligence, Scope & Requirements, then Solution Architect."""

from __future__ import annotations

from uuid import uuid4

from . import mockdata, telemetry
from .agents.foundry_client import AgentError, call_agent, setting
from .guards import apply_adr_066


def run_chain(transcript: str) -> dict:
    run_id = str(uuid4())
    with telemetry.span("scopepilot.run_chain", {"run.id": run_id}) as current:
        with telemetry.token_totals(current):
            result = {"run_id": run_id, **_run_steps(transcript)}
        current.set_attribute("chain.status", result["status"])
        current.set_attribute("chain.blocking_reasons_count", len(result["blocking_reasons"]))
        # A count only: the texts can hold customer data.
        current.set_attribute("guard_overrides", len(result["guard_overrides"]))
        return result


def _run_steps(transcript: str) -> dict:
    meeting = call_agent(setting("MEETING_AGENT_NAME", "meeting-intelligence-agent"), transcript)
    scope = call_agent(setting("SCOPE_AGENT_NAME", "scope-requirements-agent"), meeting)

    scope, overrides = apply_adr_066(scope)
    status = scope.get("status")
    if status not in ("ready", "blocked"):
        raise AgentError(f"The scope agent returned an unknown status: {status!r}")

    result = {
        "status": status,
        "blocking_reasons": scope.get("blocking_reasons", []),
        "guard_overrides": overrides,
        "meeting_intelligence": meeting,
        "scope_requirements": scope,
    }
    if status == "blocked":
        return result  # No later agent may run on a blocked scope.

    result["solution_architecture"] = call_agent(
        setting("SOLUTION_ARCHITECT_AGENT_NAME", "solution-architect-agent"),
        {"scope": scope, "component_library": mockdata.component_library()},
    )
    # Estimation and Resource Planning are added here.
    return result

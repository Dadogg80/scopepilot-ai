"""The orchestrator: Meeting Intelligence, Scope & Requirements, Solution Architect, Estimation,
then Resource Planning, Financial, a Risk & Quality review and the Proposal draft. A drafted proposal ends the run in
awaiting_approval: nothing is final until the owner decides (approvals.py).
"""

from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

from . import mockdata, telemetry
from .agents.foundry_client import AgentError, call_agent, setting
from .estimate_checks import check_estimate
from .guards import apply_adr_066, apply_financial_flags, apply_risk_blocking, apply_single_ui_task, ui_hours_review
from .plan_checks import check_plan
from .proposal import AGENT_FIELDS, build_dto, check_draft
from .pricing_tool import price_estimate


def next_monday(today: date) -> date:
    """The first Monday after today."""
    return today + timedelta(days=7 - today.weekday())


def run_chain(
    transcript: str,
    market: str = "ES-IT",
    start_date: date | None = None,
    customer_name: str = "",
    project_name: str = "",
    proposal_version: str = "1",
    run_id: str = "",
) -> dict:
    """Run the agents. A proposal is drafted only when both names are given."""
    run_id = run_id or str(uuid4())
    with telemetry.span("scopepilot.run_chain", {"run.id": run_id}) as current:
        with telemetry.token_totals(current):
            result = {"run_id": run_id, **_run_steps(transcript, market, start_date or next_monday(date.today()))}
            if customer_name and project_name:
                _propose(result, customer_name, project_name, proposal_version)
        current.set_attribute("chain.status", result["status"])
        current.set_attribute("chain.blocking_reasons_count", len(result["blocking_reasons"]))
        # A count only: the texts can hold customer data.
        current.set_attribute("guard_overrides", len(result["guard_overrides"]))
        return result


def _run_steps(transcript: str, market: str, start_date: date) -> dict:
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

    library = mockdata.component_library()
    architecture = call_agent(
        setting("SOLUTION_ARCHITECT_AGENT_NAME", "solution-architect-agent"),
        {"scope": scope, "component_library": library},
    )
    estimate = call_agent(
        setting("ESTIMATION_AGENT_NAME", "estimation-agent"),
        {"architecture": architecture, "component_library": library},
    )
    with telemetry.span("estimate.check") as check:
        estimate, corrections = check_estimate(estimate, library)
        unmerged = estimate
        estimate, ui_overrides = apply_single_ui_task(estimate)
        if review := ui_hours_review(unmerged, estimate):
            result["ui_hours_review"] = review
            check.set_attribute("estimate.ui_hours_removed", review["removed_hours"])
        result["guard_overrides"] = result["guard_overrides"] + ui_overrides
        check.set_attribute("estimate.ui_tasks_merged", bool(ui_overrides))
        check.set_attribute("estimate.corrections", len(corrections))
        check.set_attribute("estimate.new_build_hours", estimate["totals"]["new_build_hours"])
        check.set_attribute("estimate.reuse_hours", estimate["totals"]["reuse_hours"])

    result["solution_architecture"] = architecture
    result["estimation"] = estimate
    result["estimation_corrections"] = corrections

    resource_plan = None
    if planner := setting("RESOURCE_PLANNING_AGENT_NAME", "resource-planning-agent"):
        resource_plan = _plan(planner, estimate, start_date, result)
    if financial := setting("FINANCIAL_AGENT_NAME", "financial-agent"):
        result["financial"] = _price(financial, market, estimate, resource_plan)
        result["guard_overrides"] = result["guard_overrides"] + result["financial"].pop("overrides")
        if "ui_hours_review" in result:
            # So that the owner can weigh the merge in money, not only in hours.
            result["ui_hours_review"]["price_without_merge"] = price_estimate(unmerged, market)["total_price"]
    if reviewer := setting("RISK_QUALITY_AGENT_NAME", "risk-quality-agent"):
        _review(reviewer, scope, architecture, estimate, resource_plan, result)
    return result


def _propose(result: dict, customer_name: str, project_name: str, version: str) -> None:
    """Only after a review that does not block, and only from the public DTO."""
    agent_name = setting("PROPOSAL_AGENT_NAME", "proposal-agent")
    review = result.get("risk_quality")
    if not agent_name or result["status"] != "ready" or not review or "financial" not in result:
        return
    pricing = result["financial"]["pricing"]
    plan = None if result.get("resource_plan_problems") else result.get("resource_plan")
    dto = build_dto(
        result["scope_requirements"],
        plan,
        pricing,
        project_name=project_name,
        customer_name=customer_name,
        today=date.today(),
        version=version,
        project_id=f"P-{result['run_id'][:8]}",
    )
    draft = call_agent(agent_name, {key: dto[key] for key in AGENT_FIELDS})
    with telemetry.span("proposal.check") as check:
        document, problems = check_draft(draft, dto, pricing)
        check.set_attribute("proposal.problems", len(problems))
    if problems:
        result["proposal"] = {"status": "blocked", "problems": problems, "draft": draft}
        result["status"] = "blocked"
        result["blocking_reasons"] = [f"Proposal: {problem}" for problem in problems]
    else:
        result["proposal"] = {"status": "draft", "document": document, "draft": draft, "dto": dto}
        result["status"] = "awaiting_approval"


def _review(
    agent_name: str, scope: dict, architecture: dict, estimate: dict, resource_plan: dict | None, result: dict
) -> None:
    """Internal quality report. A blocking one stops the chain before any proposal."""
    financial = result.get("financial")
    report = call_agent(
        agent_name,
        {
            "scope": scope,
            "architecture": architecture,
            "estimate": estimate,
            "resource_plan": resource_plan,
            "financial": financial and {"assessment": financial["assessment"], "pricing": financial["pricing"]},
        },
    )
    with telemetry.span("risk_quality.check") as check:
        report, overrides = apply_risk_blocking(report)
        check.set_attribute("risk_quality.status", str(report.get("status")))
        check.set_attribute("risk_quality.findings", len(report.get("findings", [])))
    result["risk_quality"] = report
    result["guard_overrides"] = result["guard_overrides"] + overrides
    if report.get("blocking"):
        result["status"] = "blocked"
        reasons = [f["description"] for f in report.get("findings", []) if f.get("severity") == "blocking"]
        result["blocking_reasons"] = [f"Risk & Quality: {reason}" for reason in reasons] or [
            "Risk & Quality: the review failed"
        ]


def _plan(agent_name: str, estimate: dict, start_date: date, result: dict) -> dict | None:
    """A plan that breaks a rule is kept for inspection but never passed on."""
    team = mockdata.team_availability()
    plan = call_agent(agent_name, {"start_date": start_date.isoformat(), "estimate": estimate, "team": team})
    with telemetry.span("resource_plan.check") as check:
        problems = check_plan(plan, estimate, team, start_date)
        check.set_attribute("resource_plan.problems", len(problems))
    result["resource_plan"] = plan
    result["resource_plan_problems"] = problems
    return None if problems else plan


def _price(agent_name: str, market: str, estimate: dict, resource_plan: dict | None) -> dict:
    """The amounts come from the calculator. The agent only adds its assessment."""
    quotes = []

    def calculate_pricing(**arguments) -> dict:
        if arguments != {"market": market}:
            raise AgentError(f"The financial agent asked for another market than {market!r}")
        quotes.append(price_estimate(estimate, market))
        return quotes[-1]

    assessment = call_agent(
        agent_name,
        {"market": market, "estimate": estimate, "resource_plan": resource_plan},
        {"calculate_pricing": calculate_pricing},
    )
    if not quotes:
        raise AgentError("The financial agent answered without calling the calculator")
    assessment, overrides = apply_financial_flags(assessment, quotes[-1])
    return {"market": market, "pricing": quotes[-1], "assessment": assessment, "overrides": overrides}

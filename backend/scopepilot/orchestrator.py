"""The orchestrator: Meeting Intelligence, Scope & Requirements, Solution Architect, Estimation,
then Resource Planning, Financial, a Risk & Quality review and the Proposal draft. A drafted proposal ends the run in
awaiting_approval: nothing is final until the owner decides (approvals.py).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from contextvars import ContextVar
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from . import mockdata, telemetry
from .agents.foundry_client import AgentError, call_agent, setting
from .guards import (
    apply_adr_066,
    apply_financial_flags,
    apply_risk_blocking,
    move_deferred_requirements,
    normalise_counts,
    normalise_plan,
)
from .plan_checks import check_plan, repair_overbooking
from .stage_checkpoints import StageCheckpoints
from .sizing import EstimateCoverageError, UnknownComponentError, size_estimate
from .proposal import AGENT_FIELDS, build_dto, check_draft
from .pricing_tool import price_estimate
from .company_pricing import CompanyBasis, resolve_reference
from .volume_answers import confirmed_volumes, scope_volume_conflicts


# Scheduling constraints are unstructured in the meeting transcript. Do not guess
# their meaning when changing individual task dates.
_TIMING_MENTION = re.compile(
    r"\d|\b(?:by|before|after|until|deadline|due|deliver|delivery|launch|release|"
    r"schedule|timeline|milestone|week|month|year|monday|tuesday|wednesday|thursday|friday|"
    r"før|innen|frist|levering|leveres|lansering|uke|mån(?:ed)?|år|mandag|tirsdag|onsdag|torsdag|fredag)\b",
    re.IGNORECASE,
)


def _has_unstructured_timing(transcript: str, meeting: dict, scope: dict) -> bool:
    if _TIMING_MENTION.search(transcript):
        return True
    for data, sections in (
        (meeting, ("requirements", "decisions", "customer_preferences")),
        (scope, ("functional_requirements", "non_functional_requirements", "dependencies", "assumptions")),
    ):
        for section in sections:
            for item in data.get(section, []):
                if any(_TIMING_MENTION.search(item.get(key, "")) for key in ("text", "source_quote")):
                    return True
    return False


_STAGE_STORE: ContextVar[object | None] = ContextVar("stage_store", default=None)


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
    revision_context: dict | None = None,
    previous_result: dict | None = None,
    previous_fingerprints: dict | None = None,
    baseline_meeting: dict | None = None,
    company_pricing_reference: dict[str, str] | None = None,
    checkpoint_root: Path | None = None,
    checkpoint_store=None,
) -> dict:
    """Run the agents. A proposal is drafted only when both names are given.

    With checkpoint_root, each agent output is committed to a durable stage checkpoint and
    an identical rerun resumes from it instead of calling the agent again.
    """
    basis = resolve_reference(company_pricing_reference)
    run_id = run_id or str(uuid4())
    store = checkpoint_store or (StageCheckpoints(checkpoint_root, run_id) if checkpoint_root else None)
    token = _STAGE_STORE.set(store)
    try:
        return _run_chain_locked(
            transcript, market, start_date, customer_name, project_name, proposal_version, run_id,
            revision_context, previous_result, previous_fingerprints, baseline_meeting, basis,
        )
    finally:
        _STAGE_STORE.reset(token)


def _run_chain_locked(
    transcript: str,
    market: str,
    start_date: date | None,
    customer_name: str,
    project_name: str,
    proposal_version: str,
    run_id: str,
    revision_context: dict | None,
    previous_result: dict | None,
    previous_fingerprints: dict | None,
    baseline_meeting: dict | None,
    basis: CompanyBasis | None,
) -> dict:
    with telemetry.span("scopepilot.run_chain", {"run.id": run_id}) as current:
        with telemetry.token_totals(current):
            result = {
                "run_id": run_id,
                **_run_steps(
                    transcript,
                    market,
                    start_date or next_monday(date.today()),
                    revision_context or {},
                    previous_result or {},
                    previous_fingerprints or {},
                    baseline_meeting,
                    basis,
                ),
            }
            if customer_name and project_name:
                _propose(result, customer_name, project_name, proposal_version)
                if "proposal" in result:
                    result["executed_agents"].append(setting("PROPOSAL_AGENT_NAME", "proposal-agent"))
                    result["execution_metrics"]["executed"] += 1
        current.set_attribute("chain.status", result["status"])
        current.set_attribute("chain.blocking_reasons_count", len(result["blocking_reasons"]))
        # A count only: the texts can hold customer data.
        current.set_attribute("guard_overrides", len(result["guard_overrides"]))
        current.set_attribute("agent.executions", result["execution_metrics"]["executed"])
        current.set_attribute("agent.reused", result["execution_metrics"]["reused"])
        return result


def _fingerprint(value: dict | str) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _cached_agent(
    stage: str,
    agent_name: str,
    agent_input: dict | str,
    previous_result: dict,
    previous_fingerprints: dict,
    fingerprints: dict,
    executed: list[str],
    reused: list[str],
    *,
    previous_value: dict | None = None,
) -> dict:
    fingerprint = _fingerprint(agent_input)
    fingerprints[stage] = fingerprint
    cached = previous_value if previous_value is not None else previous_result.get(stage)
    if previous_fingerprints.get(stage) == fingerprint and isinstance(cached, dict):
        reused.append(agent_name)
        return copy.deepcopy(cached)
    store = _STAGE_STORE.get()
    key = f"{stage}_{fingerprint[:16]}"
    if store is not None:
        saved = store.committed(key)
        if isinstance(saved, dict):
            reused.append(agent_name)
            return saved
    executed.append(agent_name)
    value = call_agent(agent_name, agent_input)
    if store is not None and isinstance(value, dict):
        store.commit(key, value)
    return value


_COUNT_LISTS = ("ui_view_groups", "backend_capabilities", "reuse_items")


def _count_requirements(counts: dict) -> set[str]:
    """Collect references only from fields that deterministic sizing understands."""
    return {
        requirement
        for item in (
            counts.get("backend_core", {}),
            *(item for section in _COUNT_LISTS for item in counts.get(section, [])),
        )
        for requirement in item.get("requirement_ids", [])
    }


def _restore_unaffected_work(
    prior: dict, repaired: dict, estimate: dict, missing: set[str], catalog_ids: set[str],
) -> dict:
    """Restore only disjoint, grounded rows; never convert an unknown reuse into hours."""
    restored = copy.deepcopy(repaired)
    covered = {ref for task in estimate["tasks"] for ref in task["requirement_ids"]}
    for section, grouping in (
        ("ui_view_groups", "user_group"),
        ("backend_capabilities", "kind"),
        ("reuse_items", "component_id"),
    ):
        existing = restored.setdefault(section, [])
        for item in prior.get(section, []):
            refs = set(item.get("requirement_ids", []))
            key = item.get(grouping)
            if not refs or not refs.issubset(missing - covered) or not key:
                continue
            if section == "reuse_items" and key not in catalog_ids:
                continue
            if any(row.get("id") == item.get("id") or row.get(grouping) == key for row in existing):
                continue
            existing.append(copy.deepcopy(item))
            covered.update(refs)
    core = prior.get("backend_core", {})
    core_refs = set(core.get("requirement_ids", []))
    if (
        core_refs
        and core_refs.issubset(missing - covered)
        and not restored.get("backend_core", {}).get("entity_count")
        and core.get("entity_count")
    ):
        restored["backend_core"] = copy.deepcopy(core)
    return restored


def _reconcile_clarification_scope(scope: dict, context: dict) -> tuple[dict, list[str]]:
    """Keep prior scope unless a submitted answer is traceable to a change."""
    previous = context.get("previous_scope_interpretation") or {}
    answers = {item["clarification_id"]: item for item in context["submitted_customer_answers"]}
    answered_sources = set(answers)
    complete_sources = {key for key, answer in answers.items() if answer.get("complete")}
    for record in context.get("previous_customer_questions_and_answers", []):
        if record.get("id") not in answers:
            continue
        sources = {source["agent_id"] for source in record.get("sources", []) if source.get("agent_id")}
        answered_sources.update(sources)
        if answers[record["id"]].get("complete"):
            complete_sources.update(sources)

    revised = copy.deepcopy(scope)
    notes = []
    unattributed_addition = False
    for field in ("functional_requirements", "non_functional_requirements", "assumptions", "out_of_scope"):
        prior = previous.get(field, [])
        current = revised.get(field, [])
        prior_ids = [row.get("id") for row in prior]
        current_ids = [row.get("id") for row in current]
        if (None in prior_ids or None in current_ids or len(set(prior_ids)) != len(prior_ids)
                or len(set(current_ids)) != len(current_ids)):
            raise AgentError("Cannot reconcile a clarification revision with missing or duplicate scope IDs.")
        current_by_id = {row["id"]: row for row in current}
        merged = []
        for old in prior:
            new = current_by_id.get(old["id"])
            if new is None:
                if field == "assumptions" and complete_sources.intersection(old.get("source_item_ids", [])):
                    continue
                merged.append(copy.deepcopy(old))
                notes.append(f"Revision restored omitted {field} item {old['id']}.")
            elif new == old or answered_sources.intersection(new.get("source_item_ids", [])):
                merged.append(new)
            else:
                merged.append(copy.deepcopy(old))
                notes.append(f"Revision retained unattributed {field} item {old['id']}.")
        for new in current:
            if new["id"] not in prior_ids:
                if answered_sources.intersection(new.get("source_item_ids", [])):
                    merged.append(new)
                else:
                    unattributed_addition = True
                    notes.append(f"Revision omitted unattributed new {field} item {new['id']}.")
        revised[field] = merged
    requirement_ids = [
        row["id"] for field in ("functional_requirements", "non_functional_requirements")
        for row in revised[field]
    ]
    if len(set(requirement_ids)) != len(requirement_ids):
        raise AgentError("Cannot reconcile a clarification revision with duplicate requirement IDs.")
    old_exclusions = previous.get("out_of_scope", [])
    new_exclusions = [item for item in revised.get("out_of_scope", []) if item not in old_exclusions]
    excluded_sources = {source for item in new_exclusions for source in item.get("source_item_ids", [])}
    requirements = revised["functional_requirements"] + revised["non_functional_requirements"]
    if any(excluded_sources.intersection(item.get("source_item_ids", [])) for item in requirements):
        revised["status"] = "blocked"
        revised["blocking_reasons"] = [
            "A clarification conflicts with a retained requirement and an exclusion. Review the product scope."
        ]
    elif unattributed_addition:
        revised["status"] = "blocked"
        revised["blocking_reasons"] = [
            "A clarification introduced a requirement, assumption, or exclusion without a traceable answer. "
            "Review the product scope."
        ]
    return revised, notes


def _run_steps(
    transcript: str,
    market: str,
    start_date: date,
    revision_context: dict,
    previous_result: dict,
    previous_fingerprints: dict,
    baseline_meeting: dict | None = None,
    basis: CompanyBasis | None = None,
) -> dict:
    fingerprints: dict[str, str] = {}
    executed: list[str] = []
    reused: list[str] = []
    meeting_agent = setting("MEETING_AGENT_NAME", "meeting-intelligence-agent")
    scope_agent = setting("SCOPE_AGENT_NAME", "scope-requirements-agent")
    meeting_input = (
        {"transcript": transcript, "revision_context": revision_context} if revision_context else transcript
    )
    if baseline_meeting is not None:
        meeting = copy.deepcopy(baseline_meeting["output"])
        fingerprints["meeting_intelligence"] = baseline_meeting["fingerprint"]
        reused.append(meeting_agent)
        revision_context = {
            **revision_context,
            "scope_revision_instruction": (
                "The owner confirmed one new functional requirement after the meeting. "
                "Include owner_confirmed_addition verbatim, with its assigned ID. "
                "Preserve the confirmed requirement IDs and texts. Raise missing details as "
                "questions rather than assuming them."
            ),
        }
    else:
        meeting = _cached_agent(
            "meeting_intelligence",
            meeting_agent,
            meeting_input,
            previous_result,
            previous_fingerprints,
            fingerprints,
            executed,
            reused,
        )
    volumes = confirmed_volumes(revision_context)
    if volumes:
        revision_context = {
            **revision_context,
            "confirmed_volume_answers": volumes,
            "confirmed_volume_instruction": (
                "Put the exact confirmed counts in the applicable requirements, not only the summary. "
                "Remove stale counts for the same measure, keeping unrelated constraints unchanged."
            ),
        }
    if revision_context.get("clarification_only_revision"):
        revision_context = {
            **revision_context,
            "clarification_revision_instruction": (
                "Revise the previous scope incrementally. Preserve unchanged requirement, assumption and "
                "exclusion IDs and contents. Only change items affected by submitted answers; include the answered question's "
                "source agent ID in source_item_ids for each changed or new item. Remove a resolved assumption "
                "only when its existing source_item_ids identify a completely answered question. "
                "If a proposed scope change is uncertain, raise a blocking question instead."
            ),
        }
    scope_input = {"meeting_intelligence": meeting, "revision_context": revision_context} if revision_context else meeting
    scope = _cached_agent(
        "scope_requirements",
        scope_agent,
        scope_input,
        previous_result,
        previous_fingerprints,
        fingerprints,
        executed,
        reused,
    )

    overrides = []
    if revision_context.get("clarification_only_revision") and revision_context.get("previous_scope_interpretation"):
        scope, overrides = _reconcile_clarification_scope(scope, revision_context)
    scope, adr_overrides = apply_adr_066(scope)
    overrides += adr_overrides
    scope, deferred = move_deferred_requirements(scope)
    overrides = overrides + deferred
    status = scope.get("status")
    if status not in ("ready", "blocked"):
        raise AgentError(f"The scope agent returned an unknown status: {status!r}")

    volume_issues, unapplied_ids = scope_volume_conflicts(scope, volumes)
    if volume_issues:
        status = "blocked"
        scope["status"] = status
        scope["blocking_reasons"] = scope.get("blocking_reasons", []) + volume_issues

    if added := revision_context.get("owner_confirmed_addition"):
        functional = scope.get("functional_requirements", [])
        all_rows = functional + scope.get("non_functional_requirements", [])
        pairs = [(row.get("id"), row.get("text")) for row in all_rows]
        expected = {(row["id"], row["text"]) for row in revision_context["confirmed_requirements"]}
        expected.add((added["id"], added["text"]))
        if (set(pairs) != expected or len(pairs) != len({key for key, _ in pairs})
                or not any(row.get("id") == added["id"] and row.get("text") == added["text"] for row in functional)):
            status = "blocked"
            scope["status"] = status
            scope["blocking_reasons"] = [
                "Scope did not preserve the approved requirements and the exact confirmed addition. No estimate or proposal was generated."
            ]

    result = {
        "status": status,
        "blocking_reasons": scope.get("blocking_reasons", []),
        "guard_overrides": overrides,
        "meeting_intelligence": meeting,
        "scope_requirements": scope,
        "agent_input_fingerprints": fingerprints,
    }
    if unapplied_ids:
        result["unapplied_clarification_ids"] = unapplied_ids
    if volumes:
        result["verified_volume_answer_ids"] = sorted({item["clarification_id"] for item in volumes} - set(unapplied_ids))
    if status == "blocked":
        result["execution_metrics"] = {"executed": len(executed), "reused": len(reused)}
        result["executed_agents"] = executed
        result["reused_agents"] = reused
        return result  # No later agent may run on a blocked scope.

    library = mockdata.component_library()
    architecture_agent = setting("SOLUTION_ARCHITECT_AGENT_NAME", "solution-architect-agent")
    architecture_scope = {
        key: value
        for key, value in scope.items()
        if key not in {"status", "blocking_reasons", "open_questions"}
    }
    architecture_input = {"scope": architecture_scope, "component_library": library}
    architecture = _cached_agent(
        "solution_architecture",
        architecture_agent,
        architecture_input,
        previous_result,
        previous_fingerprints,
        fingerprints,
        executed,
        reused,
    )
    estimation_agent = setting("ESTIMATION_AGENT_NAME", "estimation-agent")
    estimation_input = {"architecture": architecture, "component_library": library}
    counts = _cached_agent(
        "estimation_counts",
        estimation_agent,
        estimation_input,
        previous_result,
        previous_fingerprints,
        fingerprints,
        executed,
        reused,
        previous_value=previous_result.get("estimation_counts"),
    )
    # Only deterministic sizing decides hours; never silently drop unsupported reuse.
    def sized(raw_counts: dict) -> tuple[dict, list[str], dict]:
        with telemetry.span("estimate.size") as sizing:
            normalized, notes = normalise_counts(raw_counts)
            try:
                estimate = size_estimate(normalized, library)
            except UnknownComponentError:
                sizing.set_attribute("estimate.failure_reason", "unknown_component")
                raise
            sizing.set_attribute("estimate.new_build_hours", estimate["totals"]["new_build_hours"])
            sizing.set_attribute("estimate.reuse_hours", estimate["totals"]["reuse_hours"])
            return normalized, notes, estimate

    try:
        counts, notes, estimate = sized(counts)
    except UnknownComponentError:
        prior = counts
        prior_refs = _count_requirements(prior)
        scoped_requirements = {
            item["id"]: item["text"]
            for section in ("functional_requirements", "non_functional_requirements")
            for item in scope.get(section, [])
            if isinstance(item.get("id"), str) and item.get("text")
        }
        required = prior_refs & scoped_requirements.keys() if scoped_requirements else prior_refs
        catalog_ids = {item["id"] for item in library}
        executed.append(estimation_agent)
        corrected = call_agent(estimation_agent, {
            **estimation_input,
            "previous_estimation_counts": prior,
            "required_scope_coverage": [
                {"id": ref, "text": scoped_requirements.get(ref)} for ref in sorted(required)
            ],
            "correction": (
                "Correct the invalid reuse entries. Use only exact catalog IDs. Preserve every ID "
                "in required_scope_coverage in a sized work item. Never count a requirement absent "
                "from the supplied scope coverage and architecture. If no catalog component applies, "
                "count new work only where the scope and architecture describe it. "
                "Do not drop covered work or invent hours. Return the complete counts object."
            ),
        })
        counts, notes, estimate = sized(corrected)
        with telemetry.span("estimate.repair.coverage") as coverage:
            if scoped_requirements and _count_requirements(counts) - scoped_requirements.keys():
                coverage.set_attribute("estimate.failure_reason", "ungrounded_repair_reference")
                raise EstimateCoverageError()
            covered = {requirement for task in estimate["tasks"] for requirement in task["requirement_ids"]}
            if missing := required - covered:
                preserved = _restore_unaffected_work(prior, counts, estimate, missing, catalog_ids)
                if preserved != counts:
                    counts, restored_notes, estimate = sized(preserved)
                    notes += restored_notes
                    covered = {requirement for task in estimate["tasks"] for requirement in task["requirement_ids"]}
                if required - covered:
                    coverage.set_attribute("estimate.failure_reason", "missing_scope_coverage")
                    raise EstimateCoverageError()
            coverage.set_attribute("estimate.required_scope_count", len(required))
        notes.append("Estimation was corrected once to use the approved component catalog.")
    result["guard_overrides"] = result["guard_overrides"] + notes

    result["solution_architecture"] = architecture
    result["estimation_counts"] = counts
    result["estimation"] = estimate

    if added:
        covered = {ref for task in estimate["tasks"] for ref in task["requirement_ids"]}
        if added["id"] not in covered:
            result.update(status="blocked", blocking_reasons=[
                "The estimate did not size the confirmed requirement. No proposal was generated."
            ], execution_metrics={"executed": len(executed), "reused": len(reused)},
                executed_agents=executed, reused_agents=reused)
            result.pop("estimation")
            return result
        result["confirmed_scope_deliverable"] = added

    resource_plan = None
    if planner := setting("RESOURCE_PLANNING_AGENT_NAME", "resource-planning-agent"):
        planning_input = {
            "start_date": start_date.isoformat(),
            "estimate": estimate,
            "team": mockdata.team_availability(),
        }
        raw_plan = _cached_agent(
            "resource_plan",
            planner,
            planning_input,
            previous_result,
            previous_fingerprints,
            fingerprints,
            executed,
            reused,
            previous_value=previous_result.get("resource_plan"),
        )
        resource_plan = _check_plan(
            raw_plan, estimate, start_date, result,
            allow_repair=not _has_unstructured_timing(transcript, meeting, scope),
        )
        if result["resource_plan_problems"]:
            result.update(
                status="blocked",
                blocking_reasons=[f"Resource Planning: {problem}" for problem in result["resource_plan_problems"]],
                execution_metrics={"executed": len(executed), "reused": len(reused)},
                executed_agents=executed,
                reused_agents=reused,
            )
            return result
    if financial := setting("FINANCIAL_AGENT_NAME", "financial-agent"):
        financial_input = {"market": market, "estimate": estimate, "resource_plan": resource_plan}
        pricing_context = {"currency": "NOK", "basis": basis.reference()} if basis else {"currency": mockdata.pricing_currency()}
        financial_fingerprint = _fingerprint({**financial_input, **pricing_context})
        fingerprints["financial"] = financial_fingerprint
        if (
            previous_fingerprints.get("financial") == financial_fingerprint
            and isinstance(previous_result.get("financial"), dict)
        ):
            result["financial"] = copy.deepcopy(previous_result["financial"])
            reused.append(financial)
        else:
            executed.append(financial)
            result["financial"] = (_price(financial, market, estimate, resource_plan, basis=basis)
                                   if basis else _price(financial, market, estimate, resource_plan))
            result["guard_overrides"] = result["guard_overrides"] + result["financial"].pop("overrides")
    if reviewer := setting("RISK_QUALITY_AGENT_NAME", "risk-quality-agent"):
        review_input = {
            "scope": scope,
            "architecture": architecture,
            "estimate": estimate,
            "resource_plan": resource_plan,
            "financial": result.get("financial")
            and {
                "assessment": result["financial"]["assessment"],
                "pricing": result["financial"]["pricing"],
            },
        }
        if revision_context:
            review_input["revision_context"] = revision_context
        report = _cached_agent(
            "risk_quality",
            reviewer,
            review_input,
            previous_result,
            previous_fingerprints,
            fingerprints,
            executed,
            reused,
        )
        _apply_review(report, result)
    result["execution_metrics"] = {"executed": len(executed), "reused": len(reused)}
    result["executed_agents"] = executed
    result["reused_agents"] = reused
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
        preserve_requirement_text=(result.get("confirmed_scope_deliverable") or {}).get("text"),
    )
    draft = call_agent(agent_name, {key: dto[key] for key in AGENT_FIELDS})
    if added := result.get("confirmed_scope_deliverable"):
        deliverables = draft.get("scope_deliverables")
        if isinstance(deliverables, list) and added["text"] not in deliverables:
            draft = {**draft, "scope_deliverables": [*deliverables, added["text"]]}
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


def _apply_review(report: dict, result: dict) -> None:
    """Apply the internal quality report. A blocking one stops the chain before any proposal."""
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


def _check_plan(
    plan: dict, estimate: dict, start_date: date, result: dict, *, allow_repair: bool = True,
) -> dict | None:
    """A plan that breaks a rule is kept for inspection but never passed on."""
    team = mockdata.team_availability()
    with telemetry.span("resource_plan.check") as check:
        plan, notes = normalise_plan(plan)
        result["guard_overrides"] = result["guard_overrides"] + notes
        problems = check_plan(plan, estimate, team, start_date)
        if allow_repair and problems and all("overbooked by " in problem for problem in problems):
            repaired = repair_overbooking(plan, estimate, team, start_date)
            if repaired is not None:
                plan = repaired
                problems = check_plan(plan, estimate, team, start_date)
                result["guard_overrides"].append("Resource plan: overbooked work moved to available capacity")
        check.set_attribute("resource_plan.problems", len(problems))
    result["resource_plan"] = plan
    result["resource_plan_problems"] = problems
    return None if problems else plan


def _price(agent_name: str, market: str, estimate: dict, resource_plan: dict | None, *, basis: CompanyBasis | None = None) -> dict:
    """The amounts come from the calculator. The agent only adds its assessment."""
    quotes = []

    def calculate_pricing(**arguments) -> dict:
        if arguments != {"market": market}:
            raise AgentError(f"The financial agent asked for another market than {market!r}")
        quotes.append(price_estimate(estimate, market, basis=basis) if basis else price_estimate(estimate, market))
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

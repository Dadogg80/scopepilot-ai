"""Run the agent chain on the golden case meeting and save the result in runs/."""

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from scopepilot import mockdata  # noqa: E402
from scopepilot import approvals, telemetry  # noqa: E402
from scopepilot.agents.foundry_client import describe_error  # noqa: E402
from scopepilot.orchestrator import run_chain  # noqa: E402
from scopepilot.transcription import as_text, transcribe  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        help="project start for resource planning, YYYY-MM-DD (default: next Monday; 2027-01-04 for the golden case)",
    )
    parser.add_argument("--audio", type=Path, help="meeting recording to use instead of the golden case")
    parser.add_argument("--customer", help="customer name (required for a proposal from --audio)")
    parser.add_argument("--project", help="project name")
    arguments = parser.parse_args()
    if not arguments.audio and not arguments.start_date:
        arguments.start_date = date(2027, 1, 4)  # the golden case's fixed start
    customer = arguments.customer or ("" if arguments.audio else "Fjordvik Reiseservice")
    project = arguments.project or ("" if arguments.audio else "Customer portal")

    traced = telemetry.configure()
    try:
        meeting = as_text(transcribe(arguments.audio)) if arguments.audio else mockdata.golden_transcript()
        result = run_chain(
            meeting,
            start_date=arguments.start_date,
            customer_name=customer,
            project_name=project,
            proposal_version=approvals.next_version(ROOT / "runs" / "approvals", customer, project),
        )
    except Exception as error:
        print(describe_error(error))
        return 1
    finally:
        telemetry.flush()

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    path = runs / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    proposal = result.get("proposal", {})
    if "document" in proposal:
        approvals.create_request(runs / "approvals", result)

    meeting, scope = result["meeting_intelligence"], result["scope_requirements"]
    print(f"Status: {result['status']}")
    for reason in result["blocking_reasons"]:
        print(f"  Blocking: {reason}")
    for label, items in (
        ("Meeting requirements", meeting.get("requirements", [])),
        ("Exclusions", meeting.get("exclusions", [])),
        ("Functional requirements", scope.get("functional_requirements", [])),
        ("Out of scope", scope.get("out_of_scope", [])),
        ("Open questions", scope.get("open_questions", [])),
    ):
        print(f"{label}: {len(items)}")
    if architecture := result.get("solution_architecture"):
        decisions = [item["decision"] for item in architecture["requirement_mapping"]]
        print(f"Requirement mappings: {decisions.count('reuse')} reuse, {decisions.count('new_build')} new_build")
    if estimate := result.get("estimation"):
        totals = estimate["totals"]
        print(f"Estimate: {totals['new_build_hours']} h new_build, {totals['reuse_hours']} h reuse (before buffer)")
        for note in result["estimation_corrections"]:
            print(f"  Corrected: {note}")
    if plan := result.get("resource_plan"):
        timeline = plan["timeline"]
        problems = result["resource_plan_problems"]
        print(
            f"Resource plan: {plan['status']}, {timeline['start_date']} to {timeline['end_date']}"
            + (f", INVALID ({len(problems)} problems, not used)" if problems else ", checks passed")
        )
        for problem in problems:
            print(f"  {problem}")
    if financial := result.get("financial"):
        pricing = financial["pricing"]
        print(
            f"Price ({pricing['market']}): {pricing['total_price']} {pricing['currency']}, "
            f"margin {pricing['margin_percent']} % ({pricing['status']})"
        )
    if review := result.get("risk_quality"):
        findings = review.get("findings", [])
        print(f"Risk & Quality: {review['status']}, {len(findings)} findings (internal)")
        for finding in findings:
            print(f"  {finding['severity']}: {finding['description']}")
    if proposal:
        print(f"Proposal: {proposal['status']}")
        if "document" in proposal:
            print(f"  Waiting for your approval: python backend/scripts/approve.py show {result['run_id'][:8]}")
    for reason in result["guard_overrides"]:
        print(f"  Guard override: {reason}")
    if review := result.get("ui_hours_review"):
        price = review.get("price_without_merge")
        print(
            f"  NEEDS REVIEW: {review['removed_hours']} h of UI work removed"
            + (f"; the price would be {price} without the merge" if price else "")
        )
    print(f"Saved to {path.relative_to(ROOT)}")
    print(f"Run id: {result['run_id']} (tracing {'on' if traced else 'off'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

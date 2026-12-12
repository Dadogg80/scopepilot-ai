"""Run the agent chain on the golden case meeting and save the result in runs/."""

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from scopepilot import mockdata  # noqa: E402
from scopepilot import telemetry  # noqa: E402
from scopepilot.agents.foundry_client import describe_error  # noqa: E402
from scopepilot.orchestrator import run_chain  # noqa: E402


def main() -> int:
    traced = telemetry.configure()
    try:
        result = run_chain(mockdata.golden_transcript())
    except Exception as error:
        print(describe_error(error))
        return 1
    finally:
        telemetry.flush()

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    path = runs / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    meeting, scope = result["meeting_intelligence"], result["scope_requirements"]
    print(f"Status: {result['status']}")
    for reason in result["blocking_reasons"]:
        print(f"  Blocking: {reason}")
    for reason in result["guard_overrides"]:
        print(f"  Not blocking (ADR-066): {reason}")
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
    print(f"Saved to {path.relative_to(ROOT)}")
    print(f"Run id: {result['run_id']} (tracing {'on' if traced else 'off'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

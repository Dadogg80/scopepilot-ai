"""Review and decide on proposal drafts.

    approve.py list
    approve.py show ID
    approve.py approve ID [--accept CODE ...] [--comment TEXT]
    approve.py reject ID --comment TEXT
    approve.py changes ID --comment TEXT
    approve.py contract ID [--customer-org-no NO] [--customer-address TEXT]

ID may be the first characters of the run id.
"""

import argparse
import getpass
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from scopepilot import approvals  # noqa: E402
from scopepilot.contract import create_contract  # noqa: E402

STORE = ROOT / "runs" / "approvals"


def main(argv: list[str] | None = None, store: Path = STORE) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("show").add_argument("id")
    for name in ("approve", "reject", "changes"):
        command = commands.add_parser(name)
        command.add_argument("id")
        command.add_argument("--comment", default="")
        command.add_argument("--by", default=getpass.getuser(), help="who decides (default: your user name)")
        if name == "approve":
            command.add_argument("--accept", action="append", default=[], metavar="CODE")
            command.add_argument("--valid-until", default="", help="YYYY-MM-DD (default: the draft's date)")
    contract = commands.add_parser("contract")
    contract.add_argument("id")
    contract.add_argument("--customer-org-no", default="")
    contract.add_argument("--customer-address", default="")
    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            for request in approvals.list_requests(store):
                print(
                    f"{request['id'][:8]}  {request['status']:<18} v{request['version']}  "
                    f"{request['customer_name']}, {request['project_name']}: {request['proposed']}"
                )
        elif args.command == "show":
            show(approvals.find_request(store, args.id), store)
        elif args.command == "contract":
            path = create_contract(store, args.id, args.customer_org_no, args.customer_address)
            print(f"Contract draft (requires legal review, not sent): {path}")
        else:
            decision = "request_changes" if args.command == "changes" else args.command
            request = approvals.decide(
                store, args.id, decision, args.by, args.comment, tuple(getattr(args, "accept", ())),
                valid_until=getattr(args, "valid_until", ""),
           
            )
            print(f"{request['id'][:8]} is now {request['status']}. Recorded in the audit log.")
            if request["status"] == "approved":
                print(f"Approved document: {store / request['id'] / 'approved.md'}")
    except approvals.ApprovalError as error:
        print(error)
        return 1
    return 0


def show(request: dict, store: Path) -> None:
    """The customer view and the internal view, as the owner must see both."""
    basis = request["basis"]
    pricing = basis["pricing"]
    print(f"{request['proposed']}  [{request['status']}, version {request['version']}]")
    print(request["consequence"])
    print("\n===== CUSTOMER VIEW =====")
    print(request["document"])
    print("===== INTERNAL VIEW (never send) =====")
    for key in ("total_cost", "total_price", "contribution", "margin_percent", "status", "floor_price", "ip_fee"):
        print(f"{key}: {pricing[key]}")
    print(f"timeline: {json.dumps(basis['resource_plan_timeline'])}")
    for finding in (basis["risk_quality"] or {}).get("findings", []):
        print(f"finding ({finding['severity']}): {finding['description']}")
    for item in basis["assumptions"]:
        print(f"assumption: {item['text']}")
    for note in basis["guard_overrides"]:
        print(f"guard override: {note}")
    if review := basis.get("ui_hours_review"):
        print(f"UI work as estimated, before the merge ({review['summed_hours']} h, {review['kept_hours']} h kept):")
        for task in review["original_tasks"]:
            print(f"  {task['hours']} h {task['name']} {task['requirement_ids']}")
    if request["decision"]:
        print(f"\nDecision: {json.dumps(request['decision'], ensure_ascii=False)}")
        if request["status"] == "approved" and not approvals.is_approval_valid(store, request["id"]):
            print("WARNING: the approved document has been changed. The approval is no longer valid.")
    elif request["required_acknowledgements"]:
        print("\nTo approve, accept each of these and give a --comment:")
        for item in request["required_acknowledgements"]:
            print(f"  --accept {item['code']}   ({item['text']})")


if __name__ == "__main__":
    sys.exit(main())

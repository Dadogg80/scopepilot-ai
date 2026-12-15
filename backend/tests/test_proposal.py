from datetime import date

import pytest

from scopepilot import orchestrator
from scopepilot.proposal import AGENT_FIELDS, build_dto, check_draft, dated_phases, display_name, draft_from_public_basis, milestone_rows, team_shares, weeks
from scopepilot.pricing_tool import price_estimate

from test_financial import GOLDEN

PRICING = price_estimate(GOLDEN, "ES-IT")
SCOPE = {
    "status": "ready",
    "blocking_reasons": [],
    "project_overview": "internal overview",
    "functional_requirements": [{"id": "FR-1", "text": "Customers log in and see their bookings."}],
    "out_of_scope": [{"id": "OS-1", "text": "Mobile app."}],
    "assumptions": [{"id": "A-1", "text": "The portal is used in a web browser."}],
}
PLAN = {"timeline": {"start_date": "2027-01-04", "end_date": "2027-02-26"}, "assignments": ["secret"]}


def dto():
    return build_dto(SCOPE, PLAN, PRICING, project_name="Portal", customer_name="Fjordvik", today=date(2026, 12, 13))


def draft(**changes):
    return {
        "status": "draft",
        "summary": "A simple customer portal.",
        "scope_deliverables": ["A portal where customers see their bookings."],
        "timeline": "Planned from 2027-01-04 to 2027-02-26, preliminary.",
        "price": "The total price is EUR 4048.50. All prices in EUR, excluding VAT.",
        "price_total": "4048.50",
        "warnings": [],
        **changes,
    }


def test_the_dto_holds_only_whitelisted_fields():
    built = dto()

    assert set(built) == {
        "project_name", "customer_name", "date", "valid_until", "proposal_version",
        "requirements", "exclusions", "assumptions", "timeline", "price",
        "project_id", "customer_obligations", "team", "milestones", "total_weeks", "payment_terms",
        "vat_note", "kickoff_duration", "postsupport_duration", "company",
    }
    assert built["price"] == {"currency": "EUR", "total_price": "4048.50", "vat": "excluded"}
    assert built["valid_until"] == "2026-12-27"
    text = str(built)
    assert not any(secret in text for secret in ("secret", "internal overview", "2309.56", "42.95"))


def test_a_clean_draft_is_rendered():
    document, problems = check_draft(draft(), dto(), PRICING)

    assert problems == []
    assert "All prices are in EUR and exclude VAT." in document and "hour" not in document.lower()
    assert "- Mobile app." in document and "- The portal is used in a web browser." in document
    assert "{{" not in document and "Rules for the template" not in document


def test_public_basis_preserves_product_capabilities_and_exclusions():
    scope = {**SCOPE, "functional_requirements": [
        {"text": "Setup Agent must assist the owner to register company, team, roles, competencies, capacity, fixed monthly costs, hourly rates, and target margin, showing a summary for correction before saving; saving and getting a draft are separate actions."},
        {"text": "Team Management Agent must show total capacity per person across roles and projects; a person can have multiple roles with separate hourly rates; internal fixed monthly cost follows the person and is shown in an internal cost overview with traceability."},
        {"text": "Distribution of fixed monthly cost between projects is out of scope and must be shown as a separate decision, not guessed or used in pricing."},
        {"text": "Estimate new features as new builds where no confirmed reuse exists; show clear new build estimates rather than unjustified discounts, especially for Entra and Resend."},
        {"text": "Offer must be professional with deliveries and prices; internal costs or margin calculations are not included in customer offers."},
    ], "out_of_scope": [{"text": "No internal cost distribution between projects included in this delivery."}]}
    pricing = {**PRICING, "currency": "NOK"}  # Synthetic calculator output, not a currency conversion.
    basis = build_dto(scope, PLAN, pricing, project_name="Synthetic V2", customer_name="Example buyer",
                      today=date(2026, 12, 13))
    rebuilt = draft_from_public_basis(basis)
    document, errors = check_draft(rebuilt, basis, pricing)

    assert not errors
    assert len(rebuilt["scope_deliverables"]) == len(scope["functional_requirements"])
    assert "fixed monthly expense settings belong to each person" in document
    assert "target profitability settings" in document
    assert "financial overview with traceability" in document
    assert "fixed monthly expenses across projects is excluded" in document
    assert "NOK 4048.50" in document and "EUR" not in document
    assert "internal cost" in scope["functional_requirements"][1]["text"]


@pytest.mark.parametrize("disclosure", [
    "The internal cost overview with traceability shows our internal cost of NOK 8000.",
    "An internal cost overview with traceability shows NOK 8000.",
    "The customer additionally pays EUR 4048.50.",
])
def test_rebuild_does_not_launder_scope_disclosures_or_wrong_currency(disclosure):
    scope = {**SCOPE, "functional_requirements": [{"text": disclosure}]}
    pricing = {**PRICING, "currency": "NOK"}
    basis = build_dto(scope, PLAN, pricing, project_name="Synthetic V2", customer_name="Example buyer",
                      today=date(2026, 12, 13))
    document, problems = check_draft(draft_from_public_basis(basis), basis, pricing)
    assert document is None and problems


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "blocked"},
        {"warnings": [{"id": "W-1", "severity": "warning", "text": "unexpected field"}]},
        {"price_total": "4048.5"},
        {"price": "The total price is EUR 5000.00."},
        {"summary": "Our margin is healthy."},
        {"summary": "This takes 66 hours."},
        {"summary": "Our cost is 2,309.56."},
        {"summary": "Add EUR 500 for extras."},
        {"summary": "Kari Senior leads the work."},
        {"summary": "Delivery by 2027-01-15."},
    ],
)
def test_anything_else_is_blocked(changes):
    document, problems = check_draft(draft(**changes), dto(), PRICING)
    assert document is None and problems


@pytest.mark.parametrize(
    "requirement, summary, deliverable",
    [
        (
            "The system shall include a Cost Management module.",
            "A Cost Management module for customer-configured financial records.",
            "The application includes a Cost Management module.",
        ),
        (
            "The application supports configurable profit margin calculations.",
            "The application supports configurable profit margin calculations.",
            "Users can configure profit margin calculations.",
        ),
        (
            "Risk management functionality shall be implemented.",
            "Risk management functionality helps customers track their own risks.",
            "The application provides risk management functionality.",
        ),
        (
            "The system supports salary administration and financial reporting.",
            "The system supports salary administration and financial reporting.",
            "Users can administer salaries and generate financial reports.",
        ),
    ],
)
def test_customer_facing_financial_features_are_allowed_when_grounded(requirement, summary, deliverable):
    basis = dto()
    basis["requirements"] = [requirement]

    document, problems = check_draft(
        draft(summary=summary, scope_deliverables=[deliverable]),
        basis,
        PRICING,
    )

    assert problems == []
    assert document is not None


@pytest.mark.parametrize(
    "disclosure",
    [
        "Our internal delivery cost is EUR 8,000.",
        "Our actual profit margin is 38%.",
        "The developer's internal hourly rate is EUR 45.",
        "Confidential employee compensation and internal risk findings.",
    ],
)
def test_confidential_disclosures_remain_blocked(disclosure):
    document, problems = check_draft(draft(summary=disclosure), dto(), PRICING)

    assert document is None
    assert problems


def test_a_grounded_feature_does_not_allow_a_confidential_value():
    basis = dto()
    basis["requirements"] = ["The system shall include a Cost Management module."]

    document, problems = check_draft(
        draft(
            summary="The Cost Management module has an internal delivery cost of EUR 8,000.",
            scope_deliverables=["The application includes a Cost Management module."],
        ),
        basis,
        PRICING,
    )

    assert document is None
    assert problems


def run(monkeypatch, review, proposal):
    sent = {}

    def fake_call(name, content, tools=None):
        sent[name] = content
        if name == "estimation-agent":
            return GOLDEN
        if name == "financial-agent":
            tools["calculate_pricing"](market="ES-IT")
            return {}
        replies = {"scope-requirements-agent": SCOPE, "risk-quality-agent": review, "proposal-agent": proposal}
        return replies.get(name, {})

    monkeypatch.setattr(
        orchestrator, "setting", lambda name, default="": "" if name == "RESOURCE_PLANNING_AGENT_NAME" else default
    )
    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    return orchestrator.run_chain("transcript", customer_name="Fjordvik", project_name="Portal"), sent


PASS = {"status": "pass", "blocking": False, "findings": []}


def test_the_proposal_agent_gets_only_the_dto(monkeypatch):
    clean = draft(timeline="The timeline will be confirmed after acceptance.")
    result, sent = run(monkeypatch, PASS, clean)

    assert set(sent["proposal-agent"]) == set(AGENT_FIELDS)
    assert result["proposal"]["status"] == "draft" and "4048.50" in result["proposal"]["document"]
    assert result["status"] == "awaiting_approval"


def test_no_proposal_after_a_blocking_review(monkeypatch):
    result, sent = run(monkeypatch, {"status": "fail", "blocking": True, "findings": []}, draft())

    assert "proposal-agent" not in sent and "proposal" not in result


def test_a_blocked_draft_blocks_the_chain(monkeypatch):
    result, _ = run(monkeypatch, PASS, draft(price_total="1.00"))

    assert result["status"] == "blocked"
    assert result["proposal"]["status"] == "blocked" and "document" not in result["proposal"]


def phase(name, start, end):
    return {"name": name, "start_date": start, "end_date": end}


def test_timeline_rows_come_from_the_phase_dates():
    start, end = "2027-01-04", "2027-02-26"
    rows = milestone_rows(
        [phase("Delivery", start, end), phase("Build", "2027-01-25", "2027-02-12"), phase("Design", start, "2027-01-08")],
        start,
        end,
    )
    assert [(r["activity"], r["week"], r["duration_weeks"]) for r in rows] == [("Design", 1, 1), ("Build", 4, 3)]
    assert (weeks(1), weeks(3)) == ("1 week", "3 weeks")


def test_team_shares_sum_to_100():
    shares = team_shares([{"role": role, "hours": 1} for role in ("mid", "tester", "pm")])
    assert sorted(row["allocation"] for row in shares) == [33, 33, 34]


def test_phase_dates_follow_the_assignments_in_any_plan():
    phases = [
        {"name": "Reuse", "start_date": "2026-12-14", "end_date": "2026-12-14", "task_ids": ["T-1", "T-2"]},
        {"name": "Build", "start_date": "2026-12-14", "end_date": "2026-12-18", "task_ids": ["T-3"]},
    ]
    work = [
        {"task_id": "T-1", "start_date": "2026-12-14", "end_date": "2026-12-14"},
        {"task_id": "T-2", "start_date": "2027-01-25", "end_date": "2027-01-25"},
        {"task_id": "T-3", "start_date": "2027-01-25", "end_date": "2027-02-12"},
    ]
    rows = milestone_rows(dated_phases(phases, work), "2026-12-14", "2027-02-19")

    assert [(r["activity"], r["week"], r["duration_weeks"]) for r in rows] == [("Reuse", 1, 7), ("Build", 7, 3)]


def test_only_lowercase_names_are_capitalised():
    assert display_name("medlems portal") == "Medlems Portal"
    assert display_name("iOS app for ACME") == "iOS app for ACME"


def test_confirmed_csv_addition_is_sized_and_included_in_a_new_proposal(monkeypatch):
    from copy import deepcopy
    from scopepilot.proposal_revision import implementation_checklist

    addition = {"id": "FR-2", "text": "Export a monthly CSV for authorized accounting staff."}
    revised_scope = deepcopy(SCOPE)
    revised_scope["functional_requirements"].append(addition)
    counts = {"backend_core": {"entity_count": 2, "requirement_ids": ["FR-1", "FR-2"]}, "ui_view_groups": [], "reuse_items": []}
    calls = []

    def mock(name, payload, tools=None):
        calls.append(name)
        if name == "scope-requirements-agent":
            assert payload["revision_context"]["owner_confirmed_addition"] == addition
            return revised_scope
        if name == "estimation-agent":
            return counts
        if name == "financial-agent":
            tools["calculate_pricing"](market="ES-IT")
            return {}
        if name == "risk-quality-agent":
            return PASS
        if name == "proposal-agent":
            assert addition["text"] in payload["requirements"]
            price = payload["price"]["total_price"]
            return draft(timeline="Preliminary; confirm dates before signing.",
                         price=f"EUR {price}, excluding VAT.", price_total=price)
        return {}

    monkeypatch.setattr(orchestrator, "call_agent", mock)
    monkeypatch.setattr(orchestrator, "setting", lambda key, default="": "" if key == "RESOURCE_PLANNING_AGENT_NAME" else default)
    result = orchestrator.run_chain(
        "Synthetic meeting notes", customer_name="Example buyer", project_name="Synthetic portal",
        proposal_version="2", baseline_meeting={"output": {"requirements": []}, "fingerprint": "baseline"},
        revision_context={"owner_confirmed_addition": addition, "confirmed_requirements": SCOPE["functional_requirements"]},
    )
    assert "meeting-intelligence-agent" not in calls
    assert any("FR-2" in task["requirement_ids"] for task in result["estimation"]["tasks"])
    assert result["status"] == "awaiting_approval", result.get("blocking_reasons")
    assert addition["text"] in result["proposal"]["document"]
    checklist = implementation_checklist({"version": "2", "deliverables": result["proposal"]["draft"]["scope_deliverables"]}, addition)
    assert checklist["tasks"][-1]["source"] == "Approved proposal v2, Requirement FR-2"

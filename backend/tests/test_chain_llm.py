"""Calls the real agents. Run with: .venv/bin/pytest -m llm"""

import re
from datetime import date

import pytest

from scopepilot import approvals, mockdata
from scopepilot.agents.foundry_client import setting
from scopepilot.guards import is_ui_task
from scopepilot.orchestrator import run_chain

MEETING_KEYS = {"requirements", "decisions", "exclusions", "open_questions", "customer_preferences"}
SCOPE_KEYS = {
    "status",
    "blocking_reasons",
    "project_overview",
    "functional_requirements",
    "non_functional_requirements",
    "in_scope",
    "out_of_scope",
    "assumptions",
    "dependencies",
    "open_questions",
}

ARCHITECTURE_KEYS = {
    "architecture_summary",
    "modules",
    "tech_choices",
    "requirement_mapping",
    "risks_and_assumptions",
    "open_technical_questions",
}

# Keyword checks against golden case 01. Exact wording varies between runs.
TIMING = r"as soon as possible|\basap\b|start(ing)? (of )?(the |this )?project|project start|start date|deadline"
VOLUME = r"(number|how many|volume).{0,60}(booking|customer|user)|(booking|customer|user)s?.{0,30}(volume|count)"
END_DATE = (
    r"end date|deadline|(delivery|completion|launch) date|go[- ]live|timeline"
    r"|when.{0,60}(ready|complete|completed|delivered|launched)"
)


def golden_deviations(meeting: dict, scope: dict) -> list[str]:
    def texts(items: list) -> str:
        return "\n".join(item["text"] for item in items).lower()

    problems = []
    for item in scope["functional_requirements"] + scope["non_functional_requirements"]:
        if re.search(TIMING, item["text"].lower()):
            problems.append(f"Timing wish listed as a requirement: {item['id']} {item['text']!r}")

    out_of_scope = texts(scope["out_of_scope"])
    for label, keyword in (("mobile app", "mobile"), ("social login", "social")):
        if keyword not in out_of_scope:
            problems.append(f"Missing from out_of_scope: {label}")
    traced = {source for item in scope["out_of_scope"] for source in item["source_item_ids"]}
    for item in meeting["exclusions"]:
        if item["id"] not in traced:
            problems.append(f"Meeting exclusion not traced in out_of_scope: {item['id']} {item['text']!r}")

    questions = texts(scope["open_questions"])
    for label, pattern in (("number of bookings or customers", VOLUME), ("desired end date", END_DATE)):
        if not re.search(pattern, questions):
            problems.append(f"No open question about the {label}")
    return problems


def keys(value) -> list[str]:
    """Every key in a nested JSON value."""
    if isinstance(value, dict):
        return list(value) + [key for item in value.values() for key in keys(item)]
    if isinstance(value, list):
        return [key for item in value for key in keys(item)]
    return []


def architecture_deviations(scope: dict, architecture: dict) -> list[str]:
    problems = []
    library_ids = {item["id"] for item in mockdata.component_library()}
    mapping = {item["requirement_id"]: item for item in architecture["requirement_mapping"]}

    for item in mapping.values():
        if item["decision"] == "reuse" and item["component_id"] not in library_ids:
            problems.append(f"Unknown component for {item['requirement_id']}: {item['component_id']!r}")
    for module in architecture["modules"]:
        if module["origin"] == "reuse" and module["library_component_id"] not in library_ids:
            problems.append(f"Unknown component in {module['id']}: {module['library_component_id']!r}")

    login = [
        item["id"]
        for item in scope["functional_requirements"]
        if re.search(r"log[- ]?in|authenticat|sign[- ]?in", item["text"].lower())
    ]
    if not login:
        problems.append("The scope has no login requirement")
    elif not any(
        mapping.get(fr, {}).get("decision") == "reuse" and mapping[fr]["component_id"] == "auth-basic"
        for fr in login
    ):
        problems.append(f"No login requirement ({', '.join(login)}) reuses auth-basic")

    problems += [f"Hours field in the architecture: {key}" for key in keys(architecture) if "hour" in key.lower()]
    return problems


def estimate_deviations(scope: dict, architecture: dict, estimate: dict) -> list[str]:
    tasks = estimate["tasks"]
    problems = []

    reuse = sorted(task["component_id"] for task in tasks if task["type"] == "reuse")
    mapped = sorted({item["component_id"] for item in architecture["requirement_mapping"] if item["decision"] == "reuse"})
    if reuse != mapped:
        problems.append(f"Reuse tasks {reuse} do not match the reused components {mapped}")

    covered = {requirement for task in tasks for requirement in task["requirement_ids"]}
    for item in scope["functional_requirements"]:
        if item["id"] not in covered:
            problems.append(f"No task for {item['id']}")

    for role in ("designer", "mid", "tester", "pm"):
        if not any(task["role"] == role and task["type"] == "new_build" for task in tasks):
            problems.append(f"No new_build task for {role}")
    if any("mobile" in task["name"].lower() for task in tasks):
        problems.append("The excluded mobile app is estimated")
    ui = [task["name"] for task in tasks if is_ui_task(task)]
    if len(ui) != 1:
        problems.append(f"Expected exactly one UI task, got {ui}")

    totals = estimate["totals"]
    if not 58 <= totals["new_build_hours"] <= 74:
        listed = [(task["role"], task["hours"], task["name"]) for task in tasks if task["type"] == "new_build"]
        problems.append(f"new_build is {totals['new_build_hours']} h, golden case 01 has 66 (58 to 74 accepted): {listed}")
    if totals["reuse_hours"] != 4:
        problems.append(f"reuse is {totals['reuse_hours']} h, golden case 01 has 4")
    money = [key for key in keys(estimate) if re.search(r"price|cost|rate|margin|discount", key.lower())]
    problems += [f"Money field in the estimate: {key}" for key in money]
    return problems


@pytest.mark.llm
def test_chain_on_golden_case(tmp_path):
    if not setting("FOUNDRY_PROJECT_ENDPOINT"):
        pytest.skip("FOUNDRY_PROJECT_ENDPOINT is not set")

    result = run_chain(
        mockdata.golden_transcript(),
        market="ES-IT",
        start_date=date(2027, 1, 4),
        customer_name="Fjordvik Reiseservice",
        project_name="Customer portal",
    )

    assert set(result["meeting_intelligence"]) == MEETING_KEYS
    assert set(result["scope_requirements"]) == SCOPE_KEYS
    assert result["status"] == "awaiting_approval", result["blocking_reasons"]  # scope, review or proposal

    assert set(result["solution_architecture"]) == ARCHITECTURE_KEYS
    problems = golden_deviations(result["meeting_intelligence"], result["scope_requirements"])
    problems += architecture_deviations(result["scope_requirements"], result["solution_architecture"])
    problems += estimate_deviations(
        result["scope_requirements"], result["solution_architecture"], result["estimation"]
    )
    assert not problems, "Deviations from golden case 01:\n" + "\n".join(problems)

    assert result["resource_plan"]["status"] == "preliminary"
    assert result["resource_plan_problems"] == []
    pricing = result["financial"]["pricing"]
    assert (pricing["total_price"], pricing["margin_percent"], pricing["status"]) == ("4048.50", "42.95", "green")
    assert result["financial"]["assessment"]["status"] == "assessed"

    review = result["risk_quality"]
    assert (review["status"], review["blocking"]) == ("pass_with_warnings", False), review["findings"]

    proposal = result["proposal"]
    assert proposal["status"] == "draft", proposal.get("problems")
    assert "4048.50" in proposal["document"]

    request = approvals.create_request(tmp_path, result)
    assert request["status"] == "awaiting_approval"
    codes = tuple(item["code"] for item in request["required_acknowledgements"])
    assert "risk_warnings" in codes
    approved = approvals.decide(tmp_path, request["id"], "approve", "test", "live test", codes)
    assert approved["status"] == "approved" and approvals.is_approval_valid(tmp_path, request["id"])

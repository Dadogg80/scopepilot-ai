"""The customer proposal: what goes to the agent, and what may come out of it.

The agent only gets the Public Proposal DTO, built here from a whitelist. The
document is rendered from the template, and everything the code already knows
(names, dates, exclusions, assumptions) is taken from the DTO, not the agent.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from . import mockdata

VALIDITY_DAYS = 14
VAT_LINE = "All prices in EUR, excluding VAT."

# Words that have no place in a customer proposal. A false hit blocks the draft,
# which is the safe direction: the owner sees why.
FORBIDDEN = re.compile(
    r"\b(costs?|margins?|buffers?|contingency|discounts?|hourly|rates?|salar(y|ies)|ip fee|"
    r"risks?|findings?|man[- ]?hours?|\d+(\.\d+)?\s*(h|hours?))\b|\binternal (note|plan|effort|review)",
    re.IGNORECASE,
)


def build_dto(
    scope: dict,
    resource_plan: dict | None,
    pricing: dict,
    *,
    project_name: str,
    customer_name: str,
    today: date,
    version: str = "1",
) -> dict:
    """Copy exactly the customer-facing fields. Nothing else may be added here."""
    requirements = scope.get("functional_requirements", []) + scope.get("non_functional_requirements", [])
    timeline = (resource_plan or {}).get("timeline") or {}
    return {
        "project_name": project_name,
        "customer_name": customer_name,
        "date": today.isoformat(),
        "valid_until": (today + timedelta(days=VALIDITY_DAYS)).isoformat(),
        "proposal_version": version,
        "requirements": [item["text"] for item in requirements],
        "exclusions": [item["text"] for item in scope.get("out_of_scope", [])],
        "assumptions": [item["text"] for item in scope.get("assumptions", [])],
        "timeline": {
            "start_date": timeline.get("start_date"),
            "end_date": timeline.get("end_date"),
            "status": "preliminary",
        },
        "price": {"currency": pricing["currency"], "total_price": pricing["total_price"], "vat": "excluded"},
    }


def render(draft: dict, dto: dict) -> str:
    """Fill the fixed template. Raises if a placeholder is left over."""
    template = (mockdata.MOCKDATA_DIR / "proposal-template.md").read_text(encoding="utf-8")
    body = template.partition("\n---\n")[0].rstrip() + "\n"

    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) or "- None"

    values = {
        "project_name": dto["project_name"],
        "customer_name": dto["customer_name"],
        "date": dto["date"],
        "valid_until": dto["valid_until"],
        "proposal_version": dto["proposal_version"],
        "summary": draft["summary"],
        "scope_deliverables": bullets(draft["scope_deliverables"]),
        "exclusions": bullets(dto["exclusions"] + [f"Assumption: {text}" for text in dto["assumptions"]]),
        "timeline": draft["timeline"],
        # The template already ends with the VAT line.
        "price": draft["price"].replace(VAT_LINE, "").strip(),
    }
    placeholders = set(re.findall(r"\{\{(\w+)\}\}", body))
    if missing := placeholders - set(values):
        raise ValueError(f"The proposal template has unknown placeholders: {sorted(missing)}")
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match[1]], body)


def disclosure_problems(document: str, dto: dict, pricing: dict) -> list[str]:
    """Internal information or unapproved figures in the rendered text."""
    problems = [f"forbidden wording: {match[0]!r}" for match in FORBIDDEN.finditer(document)]
    plain = re.sub(r"(?<=\d)[, ](?=\d{3}\b)", "", document)
    total = dto["price"]["total_price"]

    for name, value in pricing.items():
        if name != "total_price" and re.fullmatch(r"\d+\.\d\d", str(value)) and float(value):
            if value != total and re.search(rf"(?<![\d.]){re.escape(value)}(?!\d)", plain):
                problems.append(f"internal amount ({name})")
    amounts = re.findall(r"(?:EUR|€)\s?(\d+(?:\.\d+)?)|(?<![\d.-])(\d+\.\d\d)(?![\d.])", plain)
    problems += [f"amount other than the price: {a or b}" for a, b in amounts if (a or b) != total]

    dates = {dto["date"], dto["valid_until"], dto["timeline"]["start_date"], dto["timeline"]["end_date"]}
    problems += [f"date not in the basis: {d}" for d in re.findall(r"\d{4}-\d\d-\d\d", document) if d not in dates]

    for person in mockdata.team_availability()["people"]:
        if person["name"].lower() in document.lower():
            problems.append("an employee name")
    return problems


def check_draft(draft: dict, dto: dict, pricing: dict) -> tuple[str | None, list[str]]:
    """Return the rendered document and no problems, or no document and the reasons."""
    problems = []
    if draft.get("status") != "draft":
        problems.append("the agent marked the draft as blocked")
    # A warning means the agent received something it should not have.
    problems += [f"agent warning: {warning.get('text')}" for warning in draft.get("warnings", [])]
    total = dto["price"]["total_price"]
    if draft.get("price_total") != total:
        problems.append(f"price_total is {draft.get('price_total')!r}, the approved price is {total!r}")
    if total not in re.sub(r"(?<=\d),(?=\d{3}\b)", "", draft.get("price", "")):
        problems.append("the price sentence does not state the approved price")
    if not draft.get("summary") or not draft.get("scope_deliverables"):
        problems.append("the summary or the deliverables are empty")
    for field, key in (("version", "proposal_version"), ("valid_until", "valid_until"),
                       ("customer_name", "customer_name"), ("project_name", "project_name")):
        draft[field] = dto[key]  # the approval record relies on these
    if problems:
        return None, problems

    document = render(draft, dto)
    problems = disclosure_problems(document, dto, pricing)
    return (None, problems) if problems else (document, [])

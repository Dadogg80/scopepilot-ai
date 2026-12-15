"""Reads the synthetic mock data from the V4 documentation."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

from .config import setting
from .pricing import Component, CostModel, hourly_cost

MOCKDATA_DIR = Path(__file__).resolve().parents[2] / "ScopePilot_documentation_v04" / "mockdata"


def _load(name: str) -> dict:
    text = (MOCKDATA_DIR / name).read_text(encoding="utf-8")
    return json.loads(text, parse_float=Decimal, parse_int=Decimal)


def cost_model() -> CostModel:
    values = _load("team.json")["costModel"]
    return CostModel(
        holiday_pay=values["holidayPay"],
        pension=values["pension"],
        employer_tax=values["employerTax"],
        productive_hours_per_year=values["productiveHoursPerYear"],
    )


def team_availability() -> dict:
    """The team for resource planning, without salaries, costs or rates."""
    team = json.loads((MOCKDATA_DIR / "team.json").read_text(encoding="utf-8"))
    fields = ("id", "name", "role", "holidays", "bookings")
    return {
        "weeklyHours": team["weeklyHours"],
        "people": [{field: person[field] for field in fields} for person in team["people"]],
    }


def company_profile() -> dict:
    """Company details and default terms; COMPANY_PROFILE in .env can point to a private file."""
    path = Path(setting("COMPANY_PROFILE") or MOCKDATA_DIR / "company-profile.json")
    return json.loads(path.read_text(encoding="utf-8"))


def pricing_currency() -> str:
    """Return the currency actually configured for the numeric pricing basis."""
    currency = _load("rate-cards.json").get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("The rate card must declare a valid currency code")
    if any(_load(name).get("currency") != currency for name in ("cost-bases.json", "team.json")):
        raise ValueError("Rate card, cost base and team must use the same currency")
    return currency


def cost_rates(market: str = "ES-IT") -> dict[str, Decimal]:
    """Internal hourly cost per role for a market, from that market's salaries."""
    bases = _load("cost-bases.json")
    if bases["currency"] != _load("rate-cards.json")["currency"]:
        raise ValueError("Cost base and rate card use different currencies")
    if market not in bases["markets"]:
        raise ValueError(f"Unknown market '{market}'")
    model = cost_model()
    return {role: hourly_cost(salary, model) for role, salary in bases["markets"][market]["monthlySalary"].items()}


def client_rates(market: str) -> dict[str, Decimal]:
    cards = _load("rate-cards.json")
    if cards["currency"] != _load("team.json")["currency"]:
        raise ValueError("Rate card and team use different currencies")
    if market not in cards["markets"]:
        raise ValueError(f"Unknown market '{market}'")
    return cards["markets"][market]["ratePerHour"]


def component_library() -> list[dict]:
    """The components as plain JSON, for use as agent input."""
    text = (MOCKDATA_DIR / "component-library.json").read_text(encoding="utf-8")
    return json.loads(text)["components"]


def component(component_id: str) -> Component:
    for item in _load("component-library.json")["components"]:
        if item["id"] == component_id:
            return Component(
                id=component_id,
                build_hours=item["originalBuildHours"],
                build_role=item["originalBuildRole"],
                integration_hours=item["integrationHoursOnReuse"],
                integration_role=item["integrationRole"],
                ip_fee_percent=item.get("ipFeePercent", Decimal("30")),
            )
    raise ValueError(f"Unknown component '{component_id}'")


def golden_transcript() -> str:
    """The meeting input of golden case 01, without the expected output."""
    text = (MOCKDATA_DIR / "golden-case-01.md").read_text(encoding="utf-8")
    _, found, rest = text.partition("\n## Input:")
    body = rest.partition("\n")[2].partition("\n## ")[0].strip()
    if not found or not body:
        raise ValueError("No meeting input found in golden-case-01.md")
    return body

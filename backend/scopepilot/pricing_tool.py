"""The calculate_pricing function tool of the Financial agent.

The model chooses nothing but the market. The hours come from the estimate that
the code has already checked, so the model can never alter a number.
"""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal

from . import mockdata
from .company_pricing import CompanyBasis
from .pricing import WorkLine, calculate_quote

MARKETS = ("NO-UK", "ES-IT")

# The same definition must be added to the financial agent in Foundry.
TOOL_DEFINITION = {
    "type": "function",
    "name": "calculate_pricing",
    "description": (
        "Calculate internal cost, customer price, margin and margin status for the current "
        "estimate with the deterministic calculator. Call it once before answering. "
        "Never calculate or change any amount yourself."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "market": {
                "type": "string",
                "enum": list(MARKETS),
                "description": "The market given in the input message. Selects the rate card.",
            }
        },
        "required": ["market"],
        "additionalProperties": False,
    },
    "strict": True,
}


def price_estimate(estimate: dict, market: str, *, basis: CompanyBasis | None = None) -> dict:
    """Run the calculator on a checked estimate. Amounts are exact decimal strings."""
    currency = "NOK" if basis else mockdata.pricing_currency()
    new_work = [
        WorkLine(task["role"], Decimal(task["hours"]))
        for task in estimate["tasks"]
        if task["type"] == "new_build"
    ]
    reuse = [mockdata.component(task["component_id"]) for task in estimate["tasks"] if task["type"] == "reuse"]
    quote = calculate_quote(
        basis.costs if basis else mockdata.cost_rates(market),
        basis.sales if basis else mockdata.client_rates(market), new_work, reuse,
    )

    result = {name: str(value) if isinstance(value, Decimal) else value for name, value in asdict(quote).items()}
    result.pop("margin")
    if basis:
        result["rate_card_version"] = basis.version
    return {"currency": currency, "market": market, "margin_percent": str(quote.margin_percent), **result}

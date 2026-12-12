"""Deterministic pricing calculator (docs/06, chapters 11 and 12).

All arithmetic uses Decimal. The language model must never do the math itself.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from . import telemetry

CENT = Decimal("0.01")
ZERO = Decimal("0")


@dataclass(frozen=True)
class CostModel:
    """Assumptions behind the internal hourly cost. The values come from team.json."""

    holiday_pay: Decimal = Decimal("0.12")
    pension: Decimal = Decimal("0.02")
    employer_tax: Decimal = Decimal("0.14")
    productive_hours_per_year: Decimal = Decimal("1690")


@dataclass(frozen=True)
class Policy:
    new_buffer: Decimal = Decimal("0.15")
    reuse_buffer: Decimal = Decimal("0.05")
    target_margin: Decimal = Decimal("0.35")
    red_margin: Decimal = Decimal("0.25")


@dataclass(frozen=True)
class WorkLine:
    """New work."""

    role: str
    hours: Decimal


@dataclass(frozen=True)
class Component:
    """Reusable component from the component library."""

    id: str
    build_hours: Decimal
    build_role: str
    integration_hours: Decimal
    integration_role: str
    ip_fee_percent: Decimal = Decimal("30")


@dataclass(frozen=True)
class Quote:
    """Internal calculation. Must never be sent to the customer."""

    new_cost: Decimal
    new_cost_buffer: Decimal
    new_price: Decimal
    new_price_buffer: Decimal
    reuse_cost: Decimal
    reuse_cost_buffer: Decimal
    reuse_price: Decimal
    reuse_price_buffer: Decimal
    ip_fee: Decimal
    discount: Decimal
    total_cost: Decimal
    total_price: Decimal
    contribution: Decimal
    margin: Decimal
    status: str
    floor_price: Decimal

    @property
    def margin_percent(self) -> Decimal:
        return money(self.margin * 100)


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def loaded_monthly_cost(salary: Decimal, model: CostModel = CostModel()) -> Decimal:
    if salary < ZERO:
        raise ValueError("Salary cannot be negative")
    return money(salary * (1 + model.holiday_pay + model.pension) * (1 + model.employer_tax))


def hourly_cost(salary: Decimal, model: CostModel = CostModel()) -> Decimal:
    return money(loaded_monthly_cost(salary, model) * 12 / model.productive_hours_per_year)


def floor_price(cost: Decimal, target_margin: Decimal = Policy.target_margin) -> Decimal:
    """Lowest price that reaches the target margin. Rounded up to the next cent."""
    return (cost / (1 - target_margin)).quantize(CENT, rounding=ROUND_CEILING)


def margin_status(margin: Decimal, policy: Policy = Policy()) -> str:
    if margin >= policy.target_margin:
        return "green"
    if margin >= policy.red_margin:
        return "yellow"
    return "red"


def _lookup(table: Mapping[str, Decimal], role: str, what: str) -> Decimal:
    if role not in table:
        raise ValueError(f"No {what} for role '{role}'")
    return table[role]


def calculate_quote(
    cost_rates: Mapping[str, Decimal],
    client_rates: Mapping[str, Decimal],
    new_work: Sequence[WorkLine] = (),
    reuse: Sequence[Component] = (),
    discount: Decimal = ZERO,
    policy: Policy = Policy(),
) -> Quote:
    with telemetry.span("calculator.quote") as current:
        quote = _calculate_quote(cost_rates, client_rates, new_work, reuse, discount, policy)
        current.set_attribute("margin.pct", float(quote.margin_percent))
        current.set_attribute("margin.status", quote.status)
        return quote


def _calculate_quote(
    cost_rates: Mapping[str, Decimal],
    client_rates: Mapping[str, Decimal],
    new_work: Sequence[WorkLine],
    reuse: Sequence[Component],
    discount: Decimal,
    policy: Policy,
) -> Quote:
    new_cost = new_price = ZERO
    for line in new_work:
        if line.hours < ZERO:
            raise ValueError("Hours cannot be negative")
        new_cost += line.hours * _lookup(cost_rates, line.role, "internal hourly cost")
        new_price += line.hours * _lookup(client_rates, line.role, "client rate")

    reuse_cost = reuse_price = ip_fee = discount_room = ZERO
    for part in reuse:
        if min(part.build_hours, part.integration_hours, part.ip_fee_percent) < ZERO:
            raise ValueError(f"Negative values in component '{part.id}'")
        cost = part.integration_hours * _lookup(cost_rates, part.integration_role, "internal hourly cost")
        price = part.integration_hours * _lookup(client_rates, part.integration_role, "client rate")
        build_value = part.build_hours * _lookup(client_rates, part.build_role, "client rate")
        fee = money(part.ip_fee_percent / 100 * build_value)

        line_price = money(price * (1 + policy.reuse_buffer)) + fee
        if line_price >= money(build_value * (1 + policy.new_buffer)):
            raise ValueError(f"Reusing '{part.id}' is not cheaper than building it new")

        line_floor = floor_price(money(cost * (1 + policy.reuse_buffer)), policy.target_margin)
        discount_room += max(ZERO, min(fee, line_price - line_floor))
        reuse_cost += cost
        reuse_price += price
        ip_fee += fee

    if not ZERO <= discount <= discount_room:
        raise ValueError(f"Discount must be between 0 and {discount_room} (taken from the IP fee)")

    new_cost, new_price = money(new_cost), money(new_price)
    reuse_cost, reuse_price = money(reuse_cost), money(reuse_price)
    new_cost_buffer = money(new_cost * policy.new_buffer)
    new_price_buffer = money(new_price * policy.new_buffer)
    reuse_cost_buffer = money(reuse_cost * policy.reuse_buffer)
    reuse_price_buffer = money(reuse_price * policy.reuse_buffer)

    total_cost = new_cost + new_cost_buffer + reuse_cost + reuse_cost_buffer
    total_price = money(
        new_price + new_price_buffer + reuse_price + reuse_price_buffer + ip_fee - discount
    )
    if total_price <= ZERO:
        raise ValueError("Margin is undefined when the price is zero")

    contribution = total_price - total_cost
    margin = contribution / total_price
    return Quote(
        new_cost=new_cost,
        new_cost_buffer=new_cost_buffer,
        new_price=new_price,
        new_price_buffer=new_price_buffer,
        reuse_cost=reuse_cost,
        reuse_cost_buffer=reuse_cost_buffer,
        reuse_price=reuse_price,
        reuse_price_buffer=reuse_price_buffer,
        ip_fee=ip_fee,
        discount=money(discount),
        total_cost=total_cost,
        total_price=total_price,
        contribution=contribution,
        margin=margin,
        status=margin_status(margin, policy),
        floor_price=floor_price(total_cost, policy.target_margin),
    )

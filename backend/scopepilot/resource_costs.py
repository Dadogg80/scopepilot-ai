"""Deterministic, read-only NOK budgeting for the owner Setup flow."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP

_CENT = Decimal("0.01")
_MONTHS = 12
_AMOUNT = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,2})?")
_PERCENT = re.compile(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,4})?")
_VERSION = "nok-resource-cost-v1"

_EMPLOYEE_MONEY = (
    "gross_monthly_pay",
    "annual_vacation_salary_deduction",
    "annual_holiday_pay_basis",
    "annual_pension_cost",
    "annual_insurance_cost",
    "annual_other_cost",
)
_EMPLOYEE_PERCENT = ("holiday_pay_percent", "employer_contribution_percent")


class ResourceCostInputError(ValueError):
    """Safe validation errors: never include values from the request."""


def _value(payload: dict, key: str, *, percent: bool = False) -> Decimal:
    pattern = _PERCENT if percent else _AMOUNT
    value = payload.get(key)
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ResourceCostInputError(f"Enter {key} as a non-negative decimal string.")
    result = Decimal(value)
    if percent and result > 100:
        raise ResourceCostInputError(f"{key} must not exceed 100%.")
    return result


def _rounded(amount: Decimal) -> Decimal:
    return amount.quantize(_CENT, rounding=ROUND_HALF_UP)


def preview_resource_cost(payload: object) -> dict:
    """Return a budgeting breakdown, not a payroll result or a saved cost basis."""
    if not isinstance(payload, dict) or payload.get("currency") != "NOK":
        raise ResourceCostInputError("Provide resource costs in NOK.")
    kind = payload.get("kind")
    if kind == "employee":
        fields = _EMPLOYEE_MONEY + _EMPLOYEE_PERCENT
    elif kind in ("contractor", "complete_cost"):
        fields = ("monthly_cost",)
    else:
        raise ResourceCostInputError("Choose employee, contractor or complete_cost. For employee pay, use gross pay.")
    if set(payload) != {"kind", "currency", *fields}:
        raise ResourceCostInputError("Provide all required cost fields and no other fields.")

    values = {key: _value(payload, key, percent=key in _EMPLOYEE_PERCENT) for key in fields}
    if kind == "employee":
        gross = values["gross_monthly_pay"] * _MONTHS
        deduction = values["annual_vacation_salary_deduction"]
        if gross <= 0 or deduction >= gross:
            raise ResourceCostInputError("Gross pay must be positive and the vacation deduction below annual gross pay.")
        salary = gross - deduction
        holiday = _rounded(values["annual_holiday_pay_basis"] * values["holiday_pay_percent"] / 100)
        pension = values["annual_pension_cost"]
        contribution_rate = values["employer_contribution_percent"] / 100
        parts = {
            "salary_after_vacation_deduction": salary,
            "holiday_pay": holiday,
            "employer_contribution_on_pay": _rounded((salary + holiday) * contribution_rate),
            "pension": pension,
            "employer_contribution_on_pension": _rounded(pension * contribution_rate),
            "insurance": values["annual_insurance_cost"],
            "other": values["annual_other_cost"],
        }
    else:
        monthly = values["monthly_cost"]
        if monthly <= 0:
            raise ResourceCostInputError("Monthly cost must be positive.")
        parts = {"contractor_invoice" if kind == "contractor" else "complete_cost": monthly * _MONTHS}

    total = sum(parts.values(), Decimal(0))
    return {
        "kind": kind,
        "currency": "NOK",
        "calculation_version": _VERSION,
        "assumptions": {key: format(value, "f") for key, value in values.items()},
        "annual_components": {key: format(_rounded(value), "f") for key, value in parts.items()},
        "annual_cost": format(_rounded(total), "f"),
        "average_monthly_cost": format(_rounded(total / _MONTHS), "f"),
        "saved": False,
    }

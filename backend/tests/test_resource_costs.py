import pytest
from fastapi.testclient import TestClient

from scopepilot import api
from scopepilot.resource_costs import ResourceCostInputError, preview_resource_cost


EMPLOYEE = {
    "kind": "employee", "currency": "NOK",
    "gross_monthly_pay": "40000.00",
    "annual_vacation_salary_deduction": "40000.00",
    "annual_holiday_pay_basis": "440000.00",
    "holiday_pay_percent": "10",
    "employer_contribution_percent": "10",
    "annual_pension_cost": "9600",
    "annual_insurance_cost": "2400",
    "annual_other_cost": "120",
}


def test_employee_budget_breakdown_does_not_double_count_vacation_or_pension_contribution():
    result = preview_resource_cost(EMPLOYEE)
    assert result["annual_components"] == {
        "salary_after_vacation_deduction": "440000.00",
        "holiday_pay": "44000.00",
        "employer_contribution_on_pay": "48400.00",
        "pension": "9600.00",
        "employer_contribution_on_pension": "960.00",
        "insurance": "2400.00",
        "other": "120.00",
    }
    assert result["annual_cost"] == "545480.00"
    assert result["average_monthly_cost"] == "45456.67"
    assert result["saved"] is False


@pytest.mark.parametrize("kind", ["contractor", "complete_cost"])
def test_direct_cost_adds_no_employee_charges(kind):
    result = preview_resource_cost({"kind": kind, "currency": "NOK", "monthly_cost": "321.09"})
    assert result["average_monthly_cost"] == "321.09"
    assert result["annual_cost"] == "3853.08"
    assert len(result["annual_components"]) == 1


@pytest.mark.parametrize("change", [
    {"gross_monthly_pay": "0"}, {"gross_monthly_pay": 40000}, {"gross_monthly_pay": "40,000"},
    {"gross_monthly_pay": "NaN"}, {"currency": "EUR"}, {"kind": "net_pay"}, {"kind": []},
    {"net_monthly_pay": "20000"}, {"annual_holiday_pay_basis": "-1"},
    {"annual_vacation_salary_deduction": "480000"}, {"annual_pension_cost": None},
    {"holiday_pay_percent": "101"}, {"employer_contribution_percent": "Infinity"},
])
def test_invalid_or_ambiguous_inputs_are_rejected(change):
    with pytest.raises(ResourceCostInputError):
        preview_resource_cost({**EMPLOYEE, **change})


def test_owner_api_has_no_cache_no_writes_and_no_echoed_invalid_values(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "API_KEY", "test-key")
    monkeypatch.setattr(api, "RUNS", tmp_path)
    url = "/setup/resource-cost/preview"
    assert TestClient(api.app).post(url, json=EMPLOYEE).status_code == 401

    owner = TestClient(api.app, headers={"X-API-Key": "test-key"})
    response = owner.post(url, json=EMPLOYEE)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == preview_resource_cost(EMPLOYEE)
    secret_text = "private-note-invalid-value"
    invalid = owner.post(url, json={**EMPLOYEE, "gross_monthly_pay": secret_text})
    assert invalid.status_code == 422
    assert invalid.headers["Cache-Control"] == "no-store"
    assert secret_text not in invalid.text
    assert owner.post(url, content=b"{").status_code == 422
    assert owner.post(url, content=b"x" * 4097).status_code == 413
    assert list(tmp_path.iterdir()) == []

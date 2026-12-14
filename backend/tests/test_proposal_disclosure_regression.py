import pytest

from scopepilot.proposal import check_draft
from test_proposal import PRICING, draft, dto


@pytest.mark.parametrize("summary", [
    "Our margin is 43%.",
    "Our hourly rate is 45 pounds.",
    "Our cost is NOK 80000.",
    "Our cost is 80000.",
    "Profit margin calculations are 43%.",
    "Cost Management is included. Our cost is 80000.",
    "We provide risk management. The risk findings are severe.",
    "Role-based hourly rates are 45 pounds.",
])
def test_grounded_feature_does_not_authorize_confidential_claim(summary):
    basis = dto()
    basis["requirements"] = [
        "Cost Management module and configurable profit margin calculations.",
        "Risk management and role-based hourly rates.",
    ]
    document, problems = check_draft(draft(summary=summary), basis, PRICING)
    assert document is None and problems


def test_role_based_rates_are_allowed_as_functionality():
    basis = dto()
    basis["requirements"] = ["Configure role-based hourly billing rates."]
    document, problems = check_draft(
        draft(summary="Users can configure role-based hourly billing rates."), basis, PRICING,
    )
    assert document is not None and problems == []

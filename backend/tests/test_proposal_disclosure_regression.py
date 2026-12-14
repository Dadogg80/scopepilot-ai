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


# Synthetic requirements model the shape of a customer-owned financial module,
# without copying any production records or pricing values.
FEATURE_REQUIREMENTS = [
    "Companies configure their own employees, competencies, costs and sales prices.",
    "The application calculates project costs, sales prices, coverage ratio, and project margins "
    "with a default target margin of 30%.",
    "The application supports risk analyses and financial reporting.",
    "Allocate each person's fixed monthly cost across multiple projects.",
]


@pytest.mark.parametrize("summary", [
    "Users can configure employees, competencies, costs and sales prices.",
    "The system calculates project costs, sales prices, coverage ratio, and project margins.",
    "The product supports risk analyses and financial reporting.",
    "Distribute each person's fixed monthly cost across multiple projects.",
    "The system calculates project costs, sales prices, coverage ratio, and project margins "
    "with a default target margin of 30%.",
])
def test_coordinated_financial_functionality(summary):
    basis = dto()
    basis["requirements"] = FEATURE_REQUIREMENTS
    document, problems = check_draft(draft(summary=summary), basis, PRICING)
    assert document is not None and problems == []


@pytest.mark.parametrize("summary", [
    "The system calculates project costs and project margins with a default target margin of 31%.",
    "The system calculates project costs and project margins with a default target margin of 30%. "
    "Our margin is 40%.",
    "The system calculates project costs and project margins. Actual costs are confidential.",
    "The system calculates project costs and project margins, and our costs are high.",
    "Risk analyses are included. Our internal risk findings are severe.",
    "The system calculates project costs and project margins for EUR 10.",
    "The system calculates project costs and project margins with a default target margin of 30% "
    "and 22% extra.",
    "The system calculates project costs and project margins. Costs are low.",
    "We use a default target margin of 30%.",
    "The system calculates project costs and project margins. Default target margin of 30%.",
])
def test_coordinated_features_do_not_authorize_disclosure(summary):
    basis = dto()
    basis["requirements"] = FEATURE_REQUIREMENTS
    document, problems = check_draft(draft(summary=summary), basis, PRICING)
    assert document is None and problems


def test_list_does_not_authorize_an_ungrounded_concept():
    basis = dto()
    basis["requirements"] = ["The application supports Cost Management."]
    document, problems = check_draft(
        draft(summary="The system calculates project costs and project margins."), basis, PRICING,
    )
    assert document is None and problems

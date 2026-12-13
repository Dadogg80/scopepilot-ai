import pytest

from scopepilot import mockdata
from scopepilot.pricing_tool import price_estimate
from scopepilot.sizing import EstimateError, size_estimate

LIBRARY = mockdata.component_library()


def group(gid, views, complexity="forms"):
    return {"id": gid, "name": gid, "complexity": complexity, "view_count": views, "requirement_ids": [f"FR-{gid}"]}


def counts(groups=None, entities=1, capabilities=(), reuse=("auth-basic",)):
    return {
        "ui_view_groups": [group("a", 2), group("b", 1)] if groups is None else groups,
        "backend_core": {"entity_count": entities, "entities": [], "requirement_ids": ["FR-a"]},
        "backend_capabilities": list(capabilities),
        "reuse_items": [{"id": f"R-{n}", "component_id": c, "requirement_ids": ["FR-r"]} for n, c in enumerate(reuse)],
    }


def test_the_golden_counts():
    estimate = size_estimate(counts(), LIBRARY)

    assert estimate["totals"] == {"new_build_hours": 67, "reuse_hours": 4}
    assert [t["hours"] for t in estimate["tasks"]] == [16, 14, 10, 10, 10, 7, 4]
    assert [(t["low_hours"], t["high_hours"]) for t in estimate["tasks"]][:1] == [(12, 21)]
    assert estimate["tasks"][-1]["type"] == "reuse" and estimate["tasks"][-1]["high_hours"] == 5


def test_capabilities_and_no_backend():
    extra = [{"id": "C-1", "name": "Booking rules", "kind": "business_rules", "size": "large"},
             {"id": "C-2", "name": "Payment", "kind": "integration", "size": "small"}]
    hours = {t["name"]: t["hours"] for t in size_estimate(counts([], 0, extra, ()), LIBRARY)["tasks"]}

    assert (hours["Booking rules"], hours["Payment"]) == (20, 6)
    assert "Design" not in hours and hours["Testing and quality assurance"] == 7  # 6.5 rounds up


@pytest.mark.parametrize(
    "bad",
    [
        counts([group("a", -1)]),
        counts([group("a", 1, "huge")]),
        counts([group("a", 1), group("a", 1)]),
        counts(entities=1.5),
        counts(reuse=("no-such-thing",)),
        {"tasks": []},
    ],
)
def test_bad_counts_are_rejected(bad):
    with pytest.raises(EstimateError):
        size_estimate(bad, LIBRARY)


# The 66 h golden hours, priced with each market's own rates and costs.
@pytest.mark.parametrize(
    "market, cost, price, margin",
    [("ES-IT", "2309.56", "4048.50", "42.95"), ("NO-UK", "3925.73", "6957.70", "43.58")],
)
def test_each_market_has_its_own_cost_and_rates(market, cost, price, margin):
    from test_financial import GOLDEN

    pricing = price_estimate(GOLDEN, market)
    assert (pricing["total_cost"], pricing["total_price"], pricing["margin_percent"]) == (cost, price, margin)


def test_unknown_market():
    with pytest.raises(ValueError, match="Unknown market"):
        mockdata.cost_rates("XX")

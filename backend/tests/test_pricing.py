from decimal import Decimal as D

import pytest

from scopepilot import mockdata
from scopepilot.pricing import (
    WorkLine,
    calculate_quote,
    floor_price,
    hourly_cost,
    margin_status,
)

COST = mockdata.cost_rates()
LOW = mockdata.client_rates("ES-IT")


def quote(new_work=(), reuse=(), **kwargs):
    lines = [WorkLine(role, D(hours)) for role, hours in new_work]
    parts = [mockdata.component(name) for name in reuse]
    return calculate_quote(COST, LOW, lines, parts, **kwargs)


@pytest.mark.parametrize(
    "salary, expected",
    [(5000, "46.14"), (2860, "26.39"), (2140, "19.75"), (3210, "29.62"), (2500, "23.07"), (4290, "39.59")],
)
def test_hourly_cost_from_salary(salary, expected):
    assert hourly_cost(D(salary)) == D(expected)


def test_t036_reuse_auth():
    q = quote(reuse=["auth-basic"])
    assert (q.total_cost, q.total_price, q.ip_fee) == (D("193.79"), D("840.00"), D("546.00"))
    assert q.contribution == D("646.21")
    assert q.margin_percent == D("76.93")
    assert q.floor_price == D("298.14")
    assert q.status == "green"


def test_t037_auth_as_new_build():
    q = quote(new_work=[("senior", 26)])
    assert (q.total_cost, q.total_price) == (D("1379.59"), D("2093.00"))


def test_frontend_from_scratch_is_yellow():
    q = quote(new_work=[("designer", 20), ("mid", 55), ("tester", 10)])
    assert (q.total_cost, q.total_price) == (D("2615.73"), D("3967.50"))
    assert q.margin_percent == D("34.07")
    assert q.status == "yellow"
    assert q.floor_price == D("4024.20")


def test_golden_case_01():
    q = quote(
        new_work=[("mid", 24), ("mid", 12), ("designer", 10), ("tester", 12), ("pm", 8)],
        reuse=["auth-basic"],
    )
    assert (q.new_cost, q.new_cost_buffer) == (D("1839.80"), D("275.97"))
    assert (q.reuse_cost, q.reuse_cost_buffer) == (D("184.56"), D("9.23"))
    assert q.total_cost == D("2309.56")
    assert q.total_price == D("4048.50")
    assert q.contribution == D("1738.94")
    assert q.margin_percent == D("42.95")
    assert q.floor_price == D("3553.17")
    assert q.status == "green"


@pytest.mark.parametrize(
    "margin, status",
    [("0.35", "green"), ("0.3499", "yellow"), ("0.25", "yellow"), ("0.2499", "red"), ("-0.1", "red")],
)
def test_margin_thresholds(margin, status):
    assert margin_status(D(margin)) == status


def test_standard_example_floor():
    assert floor_price(D("110000")) == D("169230.77")


def test_discount_comes_from_ip_fee():
    q = quote(reuse=["auth-basic"], discount=D("100"))
    assert q.total_price == D("740.00")


@pytest.mark.parametrize("discount", ["-1", "543"])
def test_discount_outside_limits_is_rejected(discount):
    # The maximum discount is 840.00 - 298.14 = 541.86
    with pytest.raises(ValueError):
        quote(reuse=["auth-basic"], discount=D(discount))


def test_missing_rate_and_unknown_data_are_rejected():
    with pytest.raises(ValueError):
        quote(new_work=[("astronaut", 1)])
    with pytest.raises(ValueError):
        mockdata.client_rates("XX")
    with pytest.raises(ValueError):
        mockdata.component("does-not-exist")
    with pytest.raises(ValueError):
        quote()


def test_team_rates_match_salaries():
    model = mockdata.cost_model()
    for person in mockdata._load("team.json")["people"]:
        assert hourly_cost(person["monthlySalary"], model) == person["costRatePerHour"], person["id"]

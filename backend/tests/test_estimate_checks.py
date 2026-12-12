import pytest

from scopepilot import mockdata
from scopepilot.estimate_checks import EstimateError, check_estimate

LIBRARY = mockdata.component_library()


def task(kind="new_build", role="mid", hours=10, low=8, high=13, component_id=None):
    return {
        "id": "T-1",
        "type": kind,
        "role": role,
        "hours": hours,
        "low_hours": low,
        "high_hours": high,
        "component_id": component_id,
    }


REUSE = task("reuse", "senior", 4, 4, 5, "auth-basic")


def test_sums_are_recomputed():
    wrong = {"tasks": [task(), REUSE], "totals_by_role": [], "totals": {"new_build_hours": 99, "reuse_hours": 0}}

    checked, corrections = check_estimate(wrong, LIBRARY)

    assert checked["totals"] == {"new_build_hours": 10, "reuse_hours": 4}
    by_role = {row["role"]: (row["new_build_hours"], row["reuse_hours"]) for row in checked["totals_by_role"]}
    assert (by_role["mid"], by_role["senior"], by_role["pm"]) == ((10, 0), (0, 4), (0, 0))
    assert len(by_role) == 6
    assert len(corrections) == 2
    assert check_estimate(checked, LIBRARY)[1] == []


@pytest.mark.parametrize(
    "bad",
    [
        task(low=11),
        task(high=9),
        task(role="ceo"),
        task("reuse", "senior", 26, 26, 27, "auth-basic"),
        task("reuse", "senior", 4, 4, 5, "no-such-component"),
    ],
)
def test_invalid_tasks_are_rejected(bad):
    with pytest.raises(EstimateError):
        check_estimate({"tasks": [bad]}, LIBRARY)


def test_an_empty_estimate_is_rejected():
    with pytest.raises(EstimateError):
        check_estimate({"tasks": []}, LIBRARY)

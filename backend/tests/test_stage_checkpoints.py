import pytest

from scopepilot.stage_checkpoints import CheckpointConflict, StageCheckpoints

STAGES = ["meeting", "scope", "estimate", "plan", "proposal"]


def test_resume_after_crash_between_stages_skips_committed_work(tmp_path):
    first = StageCheckpoints(tmp_path, "run-1")
    executed = []
    for stage in STAGES[:2]:
        executed.append(stage)
        first.commit(stage, {"stage": stage})
    # Simulated worker kill: a new process reopens the same run.
    resumed = StageCheckpoints(tmp_path, "run-1")
    while (stage := resumed.next_stage(STAGES)) is not None:
        executed.append(stage)
        resumed.commit(stage, {"stage": stage})
    assert executed == STAGES
    assert resumed.next_stage(STAGES) is None


def test_identical_recommit_is_a_no_op_and_does_not_duplicate(tmp_path):
    store = StageCheckpoints(tmp_path, "run-2")
    assert store.commit("scope", {"items": [1, 2]}) is True
    assert store.commit("scope", {"items": [1, 2]}) is False
    assert store.committed("scope") == {"items": [1, 2]}


def test_different_output_for_a_committed_stage_is_rejected(tmp_path):
    store = StageCheckpoints(tmp_path, "run-3")
    store.commit("estimate", {"hours": 44})
    with pytest.raises(CheckpointConflict):
        store.commit("estimate", {"hours": 37})
    assert store.committed("estimate") == {"hours": 44}


def test_a_partial_write_leaves_no_checkpoint(tmp_path):
    store = StageCheckpoints(tmp_path, "run-4")
    (tmp_path / "run-4" / "checkpoints" / "plan.tmp").write_text("{partial", encoding="utf-8")
    assert store.committed("plan") is None
    assert store.next_stage(["plan"]) == "plan"


@pytest.mark.parametrize("name", ["../x", "a/b", ""])
def test_invalid_stage_names_are_rejected(tmp_path, name):
    with pytest.raises(ValueError):
        StageCheckpoints(tmp_path, "run-5").commit(name, {})

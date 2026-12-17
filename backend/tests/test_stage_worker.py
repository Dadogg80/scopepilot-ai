import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from scopepilot.stage_checkpoints import StageCheckpoints
from scopepilot.stage_worker import LeaseHeld, acquire, release, run_stages

STAGES = ["meeting", "scope", "estimate", "plan"]

WORKER = textwrap.dedent(
    """
    import os, sys
    from pathlib import Path
    from scopepilot.stage_worker import run_stages

    root, run_id, kill_at = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    stages = ["meeting", "scope", "estimate", "plan"]

    def runner(stage, previous):
        with open(root / "calls.log", "a") as log:
            log.write(stage + "\\n")
        if stage == kill_at:
            os._exit(9)  # a hard kill mid-stage, before the checkpoint is written
        return {"stage": stage}

    run_stages(root, run_id, stages, runner, owner=sys.argv[4], now=float(sys.argv[5]))
    """
)


def _run_worker(root: Path, run_id: str, kill_at: str, owner: str, now: float) -> int:
    src = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", WORKER, str(root), run_id, kill_at, owner, str(now)],
        cwd=src, env={"PYTHONPATH": str(src), "PATH": "/usr/bin:/bin"}, capture_output=True,
    )
    return result.returncode


def test_killed_worker_resumes_without_rerunning_committed_stages(tmp_path):
    assert _run_worker(tmp_path, "run-k", "estimate", "w1", 1000.0) == 9
    assert (tmp_path / "run-k" / "lease.json").exists()  # the dead worker left its lease

    # Lease expired (its window was 60 s): a second worker takes over and resumes.
    assert _run_worker(tmp_path, "run-k", "never", "w2", 1000.0 + 61) == 0

    calls = (tmp_path / "calls.log").read_text().split()
    assert calls == ["meeting", "scope", "estimate", "estimate", "plan"]
    store = StageCheckpoints(tmp_path, "run-k")
    assert [store.committed(s) for s in STAGES] == [{"stage": s} for s in STAGES]
    assert not (tmp_path / "run-k" / "lease.json").exists()


def test_live_lease_blocks_a_second_worker(tmp_path):
    acquire(tmp_path, "run-l", "w1", now=100.0)
    with pytest.raises(LeaseHeld):
        acquire(tmp_path, "run-l", "w2", now=120.0)
    release(tmp_path, "run-l")
    acquire(tmp_path, "run-l", "w2", now=120.0)


def test_stale_lease_is_taken_over_once(tmp_path):
    acquire(tmp_path, "run-s", "w1", now=0.0, lease_seconds=10)
    acquire(tmp_path, "run-s", "w2", now=11.0, lease_seconds=10)
    assert json.loads((tmp_path / "run-s" / "lease.json").read_text())["owner"] == "w2"
    with pytest.raises(LeaseHeld):
        acquire(tmp_path, "run-s", "w3", now=12.0, lease_seconds=10)


def test_completed_run_is_not_rerun(tmp_path):
    calls = []
    runner = lambda stage, previous: calls.append(stage) or {"s": stage}
    assert run_stages(tmp_path, "run-c", STAGES, runner, owner="w1", now=0.0) == STAGES
    assert run_stages(tmp_path, "run-c", STAGES, runner, owner="w2", now=500.0) == []
    assert calls == STAGES

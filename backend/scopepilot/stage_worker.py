"""A file-based worker for one run: an exclusive lease, then committed stages in order.

The lease is created with O_EXCL, so only one live worker can hold a run. A lease whose
expiry has passed may be taken over. Takeover is a rename of the stale lease to a unique
name before a new exclusive create, so two takeovers cannot both succeed. The worker commits
each stage through StageCheckpoints, so a killed worker resumes at the first uncommitted stage.
PostgreSQL-backed claims replace this when P2 moves to the database.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable
from pathlib import Path

from .stage_checkpoints import StageCheckpoints


class LeaseHeld(Exception):
    """Another worker holds an unexpired lease for this run."""


def _lease_path(root: Path, run_id: str) -> Path:
    return root / run_id / "lease.json"


def acquire(root: Path, run_id: str, owner: str, now: float, lease_seconds: float = 60.0) -> None:
    path = _lease_path(root, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = json.dumps({"owner": owner, "expires_at": now + lease_seconds})
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        current = json.loads(path.read_text(encoding="utf-8"))
        if current["expires_at"] > now:
            raise LeaseHeld(f"Run {run_id} is claimed by {current['owner']}") from None
        stale = path.with_name(f"lease.stale-{uuid.uuid4().hex}")
        try:
            os.replace(path, stale)
        except FileNotFoundError:
            raise LeaseHeld(f"Run {run_id} was taken over concurrently") from None
        stale.unlink(missing_ok=True)
        return acquire(root, run_id, owner, now, lease_seconds)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(record)
        handle.flush()
        os.fsync(handle.fileno())


def release(root: Path, run_id: str) -> None:
    _lease_path(root, run_id).unlink(missing_ok=True)


def run_stages(
    root: Path,
    run_id: str,
    stages: list[str],
    runner: Callable[[str, dict], dict],
    owner: str,
    now: float,
    lease_seconds: float = 60.0,
) -> list[str]:
    """Run every uncommitted stage in order and return the stages this call executed."""
    acquire(root, run_id, owner, now, lease_seconds)
    executed: list[str] = []
    try:
        checkpoints = StageCheckpoints(root, run_id)
        while (stage := checkpoints.next_stage(stages)) is not None:
            previous = {name: checkpoints.committed(name) for name in stages}
            output = runner(stage, previous)
            executed.append(stage)
            checkpoints.commit(stage, output)
    finally:
        release(root, run_id)
    return executed

"""The durable stage worker on PostgreSQL: a run lease, then checkpointed stages in order.

Same behaviour as stage_worker.run_stages, with the lease and checkpoints in the database.
A worker that dies mid-stage leaves no committed output; the next worker claims the expired
lease and reruns only the uncommitted stage. Committed stages are never rerun.
"""

from __future__ import annotations

from collections.abc import Callable

from . import lease_store, pg_checkpoints
from .stage_worker import LeaseHeld


def run_stages(
    connection,
    run_id: str,
    stages: list[str],
    runner: Callable[[str, dict], dict],
    owner: str,
    lease_seconds: float = 60.0,
) -> list[str]:
    """Run every uncommitted stage in order and return the stages this call executed."""
    if not lease_store.claim(connection, run_id, owner, lease_seconds):
        raise LeaseHeld(f"Run {run_id} is claimed by another worker")
    executed: list[str] = []
    try:
        while (stage := pg_checkpoints.next_stage(connection, run_id, stages)) is not None:
            previous = {name: pg_checkpoints.committed(connection, run_id, name) for name in stages}
            output = runner(stage, previous)
            executed.append(stage)
            pg_checkpoints.commit(connection, run_id, stage, output)
            if not lease_store.renew(connection, run_id, owner, lease_seconds):
                raise LeaseHeld(f"Lease for run {run_id} was lost")
    finally:
        lease_store.release(connection, run_id, owner)
    return executed

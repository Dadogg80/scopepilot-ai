"""PostgreSQL stage checkpoints with the same contract as stage_checkpoints.StageCheckpoints.

A committed stage is never rewritten. Re-committing identical output is a no-op; different
output for a committed stage raises CheckpointConflict. The insert is atomic, so two workers
racing on the same stage cannot both store different outputs.
"""

from __future__ import annotations

import hashlib
import json

from .stage_checkpoints import CheckpointConflict


def _digest(output: dict) -> str:
    body = json.dumps(output, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _check_stage(stage: str) -> None:
    if not stage.replace("_", "").isalnum():
        raise ValueError("Invalid stage name")


def committed(connection, run_id: str, stage: str) -> dict | None:
    _check_stage(stage)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT output FROM runs.stage_checkpoints WHERE run_id = %s AND stage = %s",
            (run_id, stage),
        )
        row = cursor.fetchone()
    return row[0] if row else None


def commit(connection, run_id: str, stage: str, output: dict) -> bool:
    """True when stored now, False when identical output already exists."""
    _check_stage(stage)
    digest = _digest(output)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO runs.stage_checkpoints (run_id, stage, sha256, output) "
            "VALUES (%s, %s, %s, %s::jsonb) ON CONFLICT (run_id, stage) DO NOTHING RETURNING 1",
            (run_id, stage, digest, json.dumps(output, sort_keys=True)),
        )
        stored = cursor.fetchone() is not None
        if not stored:
            cursor.execute(
                "SELECT sha256 FROM runs.stage_checkpoints WHERE run_id = %s AND stage = %s",
                (run_id, stage),
            )
            existing_digest = cursor.fetchone()[0]
    if stored:
        connection.commit()
        return True
    connection.rollback()
    if existing_digest != digest:
        raise CheckpointConflict(f"Stage {stage} already has different committed output")
    return False


def next_stage(connection, run_id: str, stages: list[str]) -> str | None:
    """The first stage without a checkpoint; committed stages are never rerun."""
    return next((stage for stage in stages if committed(connection, run_id, stage) is None), None)


class RunCheckpoints:
    """Per-run adapter with the StageCheckpoints interface, backed by PostgreSQL."""

    def __init__(self, connection, run_id: str) -> None:
        self._connection = connection
        self._run_id = run_id

    def committed(self, stage: str) -> dict | None:
        return committed(self._connection, self._run_id, stage)

    def commit(self, stage: str, output: dict) -> bool:
        return commit(self._connection, self._run_id, stage, output)

    def next_stage(self, stages: list[str]) -> str | None:
        return next_stage(self._connection, self._run_id, stages)


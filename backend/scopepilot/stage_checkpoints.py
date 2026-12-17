"""Durable stage checkpoints for a run: commit each validated stage once, resume after a crash.

A checkpoint is written atomically (temporary file, fsync, rename). Committing the same
stage again with identical content is a no-op; different content for a committed stage
is rejected, so a retried worker can never silently replace an approved output.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


class CheckpointConflict(Exception):
    """A committed stage was given different content."""


class StageCheckpoints:
    def __init__(self, root: Path, run_id: str) -> None:
        self._dir = root / run_id / "checkpoints"
        self._dir.mkdir(parents=True, exist_ok=True)

    def _path(self, stage: str) -> Path:
        if not stage.replace("_", "").isalnum():
            raise ValueError("Invalid stage name")
        return self._dir / f"{stage}.json"

    def committed(self, stage: str) -> dict | None:
        try:
            return json.loads(self._path(stage).read_text(encoding="utf-8"))["output"]
        except FileNotFoundError:
            return None

    def commit(self, stage: str, output: dict) -> bool:
        """Return True when written now, False when an identical checkpoint already exists."""
        body = json.dumps(output, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        existing = self.committed(stage)
        if existing is not None:
            if hashlib.sha256(json.dumps(existing, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest() != digest:
                raise CheckpointConflict(f"Stage {stage} already has different committed output")
            return False
        target = self._path(stage)
        temporary = target.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump({"sha256": digest, "output": output}, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        return True

    def next_stage(self, stages: list[str]) -> str | None:
        """The first stage without a checkpoint; committed stages are never rerun."""
        return next((stage for stage in stages if self.committed(stage) is None), None)

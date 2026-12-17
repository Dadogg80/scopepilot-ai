"""Versioned clarification and offer drafts. Saving, reopening or approving sends nothing.

A draft version is append-only. Sending is a separate, explicit action that records the
exact version sent once; a later revision never changes a version that was already sent.
No outbound mail is wired here: the send hook is injected by the caller.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path

KINDS = ("clarification", "offer")


class DraftError(Exception):
    """The draft request is invalid or conflicts with a version already sent."""


def _dir(root: Path, run_id: str, kind: str) -> Path:
    if kind not in KINDS:
        raise DraftError("Unknown draft kind")
    return root / run_id / "drafts" / kind


def _versions(directory: Path) -> list[dict]:
    if not directory.exists():
        return []
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(directory.glob("v*.json"))]


def save_version(root: Path, run_id: str, kind: str, body: str) -> dict:
    """Append a new version. Nothing is sent."""
    directory = _dir(root, run_id, kind)
    directory.mkdir(parents=True, exist_ok=True)
    existing = _versions(directory)
    number = len(existing) + 1
    record = {
        "version": number,
        "body": body,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "sent": False,
    }
    target = directory / f"v{number:04d}.json"
    temporary = target.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, target)
    return record


def reopen(root: Path, run_id: str, kind: str) -> dict | None:
    """Read the latest version. Reopening never sends or changes anything."""
    versions = _versions(_dir(root, run_id, kind))
    return versions[-1] if versions else None


def send(root: Path, run_id: str, kind: str, version: int, transport: Callable[[str], None]) -> dict:
    """Send one stored version exactly once, when explicitly requested."""
    directory = _dir(root, run_id, kind)
    path = directory / f"v{version:04d}.json"
    if not path.exists():
        raise DraftError("Version not found")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["sent"]:
        raise DraftError("This version was already sent")
    transport(record["body"])
    record["sent"] = True
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    return record

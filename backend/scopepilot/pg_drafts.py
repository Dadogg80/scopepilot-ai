"""Versioned drafts in PostgreSQL. Same rules as drafts.py: append-only, one send per version.

Each run and kind has one document (kind "drafts", key "<run>.<kind>") holding all versions.
Writes use the document version as an optimistic check, so two writers cannot both append
the same version number.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from . import drafts, pg_documents

DOCUMENT_KIND = "drafts"


def _key(run_id: str, kind: str) -> str:
    if kind not in drafts.KINDS:
        raise drafts.DraftError("Unknown draft kind")
    return f"{run_id}.{kind}"


def _load(connection, run_id: str, kind: str) -> tuple[int | None, list[dict]]:
    found = pg_documents.get(connection, DOCUMENT_KIND, _key(run_id, kind))
    if found is None:
        return None, []
    return found[0], found[1]["versions"]


def save_version(connection, run_id: str, kind: str, body: str) -> dict:
    """Append a new version. Nothing is sent."""
    version, versions = _load(connection, run_id, kind)
    record = {
        "version": len(versions) + 1,
        "body": body,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "sent": False,
    }
    try:
        pg_documents.put(connection, DOCUMENT_KIND, _key(run_id, kind), {"versions": versions + [record]},
                         expected_version=version)
    except pg_documents.DocumentConflict:
        raise drafts.DraftError("The draft changed while it was being saved. Retry.") from None
    return record


def reopen(connection, run_id: str, kind: str) -> dict | None:
    """Read the latest version. Reopening never sends or changes anything."""
    _, versions = _load(connection, run_id, kind)
    return versions[-1] if versions else None


def send(connection, run_id: str, kind: str, version: int, transport: Callable[[str], None]) -> dict:
    """Send one stored version exactly once. The sent flag is written only after the transport succeeds."""
    current, versions = _load(connection, run_id, kind)
    if not 1 <= version <= len(versions):
        raise drafts.DraftError("Version not found")
    record = versions[version - 1]
    if record["sent"]:
        raise drafts.DraftError("This version was already sent")
    transport(record["body"])
    versions[version - 1] = {**record, "sent": True}
    try:
        pg_documents.put(connection, DOCUMENT_KIND, _key(run_id, kind), {"versions": versions},
                         expected_version=current)
    except pg_documents.DocumentConflict:
        raise drafts.DraftError("The draft changed during sending; the version was sent. Check before retrying.") from None
    return versions[version - 1]

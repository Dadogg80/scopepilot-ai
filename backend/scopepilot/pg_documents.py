"""JSON documents for run state in PostgreSQL, keyed by (kind, key).

put with expected_version gives optimistic concurrency: a write fails when another writer
changed the document since it was read. Kinds and keys are validated so they can't address
arbitrary rows.
"""

from __future__ import annotations

import json
import re

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


class DocumentConflict(Exception):
    """The document changed since the caller read it."""


def _check(name: str, value: str) -> None:
    if not _NAME.fullmatch(value):
        raise ValueError(f"Invalid {name}")


def get(connection, kind: str, key: str) -> tuple[int, dict] | None:
    _check("kind", kind)
    _check("key", key)
    with connection.cursor() as cursor:
        cursor.execute("SELECT version, body FROM runs.documents WHERE kind = %s AND key = %s", (kind, key))
        row = cursor.fetchone()
    return (row[0], row[1]) if row else None


def put(connection, kind: str, key: str, body: dict, expected_version: int | None = None) -> int:
    """Store the document and return its new version. expected_version None creates only."""
    _check("kind", kind)
    _check("key", key)
    payload = json.dumps(body, sort_keys=True, ensure_ascii=False)
    with connection.cursor() as cursor:
        if expected_version is None:
            cursor.execute(
                "INSERT INTO runs.documents (kind, key, body) VALUES (%s, %s, %s::jsonb) "
                "ON CONFLICT (kind, key) DO NOTHING RETURNING version",
                (kind, key, payload),
            )
        else:
            cursor.execute(
                "UPDATE runs.documents SET body = %s::jsonb, version = version + 1, updated_at = now() "
                "WHERE kind = %s AND key = %s AND version = %s RETURNING version",
                (payload, kind, key, expected_version),
            )
        row = cursor.fetchone()
    if row is None:
        connection.rollback()
        raise DocumentConflict(f"{kind}/{key} changed or already exists")
    connection.commit()
    return row[0]


def keys(connection, kind: str) -> list[str]:
    _check("kind", kind)
    with connection.cursor() as cursor:
        cursor.execute("SELECT key FROM runs.documents WHERE kind = %s ORDER BY key", (kind,))
        return [row[0] for row in cursor.fetchall()]


def upsert(connection, kind: str, key: str, body: dict) -> int:
    """Create or replace the document and return its version. For records the caller owns."""
    _check("kind", kind)
    _check("key", key)
    payload = json.dumps(body, sort_keys=True, ensure_ascii=False)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO runs.documents (kind, key, body) VALUES (%s, %s, %s::jsonb) "
            "ON CONFLICT (kind, key) DO UPDATE SET body = EXCLUDED.body, "
            "version = runs.documents.version + 1, updated_at = now() RETURNING version",
            (kind, key, payload),
        )
        version = cursor.fetchone()[0]
    connection.commit()
    return version


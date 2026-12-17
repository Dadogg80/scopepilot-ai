"""PostgreSQL storage for approval requests and the audit log.

Request documents live in runs.documents (kind "requests") and audit records in runs.audit_log.
Approved and draft markdown stays on disk under `root`, so the approved text is still a file that
is hashed on every validity check. A lineage lock is a PostgreSQL advisory lock held on a
dedicated connection for the whole guarded block.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

from . import database, pg_documents


class PgRequestStore:
    def __init__(self, root: Path, connection=None) -> None:
        self.root = root
        self._connection = connection
        self._held = None

    @contextlib.contextmanager
    def _conn(self) -> Iterator:
        if self._held is not None:
            yield self._held
            return
        if self._connection is not None:
            yield self._connection
            return
        connection = database.connect()
        try:
            yield connection
        finally:
            connection.close()

    def folder(self, request_id: str) -> Path:
        return self.root / request_id

    def __truediv__(self, other: str) -> Path:
        # Markdown and other text artifacts stay on disk under root, so path joins still work.
        return self.root / other

    def list_bodies(self) -> list[dict]:
        with self._conn() as connection:
            rows = [pg_documents.get(connection, "requests", key) for key in pg_documents.keys(connection, "requests")]
        return [body for row in rows if row for body in [row[1]]]

    def save(self, request: dict) -> None:
        with self._conn() as connection:
            pg_documents.upsert(connection, "requests", request["id"], request)

    def append_audit(self, record: dict) -> None:
        with self._conn() as connection:
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO runs.audit_log (body) VALUES (%s::jsonb)", (json.dumps(record, ensure_ascii=False),))
            connection.commit()

    def audit_records(self) -> list[dict]:
        with self._conn() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT body FROM runs.audit_log ORDER BY id")
                return [row[0] for row in cursor.fetchall()]

    @contextlib.contextmanager
    def lineage_lock(self, lineage_id: str) -> Iterator[None]:
        if self._held is not None:
            # Already inside a guarded block on this store: a second session would wait on itself.
            yield
            return
        key = int(hashlib.sha256(lineage_id.encode("utf-8")).hexdigest()[:15], 16)
        connection = self._connection or database.connect()
        owned = self._connection is None
        previous = self._held
        self._held = connection
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", (key,))
            connection.commit()
            try:
                yield
            finally:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_unlock(%s)", (key,))
                connection.commit()
        finally:
            self._held = previous
            if owned:
                connection.close()

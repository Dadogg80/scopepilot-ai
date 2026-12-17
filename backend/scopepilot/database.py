"""PostgreSQL connection with Microsoft Entra tokens and forward-only SQL migrations.

No password is stored. The Container App's managed identity (or a developer's `az login`)
requests a short-lived token for the Azure Database for PostgreSQL scope. Migrations are
applied in file-name order and recorded once in `schema_migrations`.
"""

from __future__ import annotations

import os
from pathlib import Path

AAD_SCOPE = "https://ossrdbms-aad.database.windows.net/.default"
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "sql"


class DatabaseConfigError(Exception):
    """A required database setting is missing."""


def connection_settings(environ: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ if environ is None else environ
    host = env.get("POSTGRES_HOST", "").strip()
    database = env.get("POSTGRES_DATABASE", "scopepilot").strip()
    user = env.get("POSTGRES_USER", "").strip()
    if not host or not user:
        raise DatabaseConfigError("POSTGRES_HOST and POSTGRES_USER must be set")
    return {"host": host, "dbname": database, "user": user, "sslmode": "require"}


def access_token() -> str:
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential().get_token(AAD_SCOPE).token


def connect(environ: dict[str, str] | None = None):
    import psycopg

    settings = connection_settings(environ)
    return psycopg.connect(**settings, password=access_token())


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(path for path in directory.glob("*.sql") if path.name[:3].isdigit())


def migrate(connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply unapplied migrations in order. Returns the names applied by this call."""
    applied_now: list[str] = []
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        cursor.execute("SELECT name FROM schema_migrations")
        done = {row[0] for row in cursor.fetchall()}
        for path in migration_files(directory):
            if path.name in done:
                continue
            cursor.execute(path.read_text(encoding="utf-8"))
            cursor.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied_now.append(path.name)
    connection.commit()
    return applied_now


def applied_migrations(connection) -> list[str]:
    """Names of migrations recorded as applied, in order. Read-only."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM schema_migrations ORDER BY name")
        return [row[0] for row in cursor.fetchall()]


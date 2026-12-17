import pytest

from scopepilot import database


def test_connection_settings_need_host_and_identity_and_never_hold_a_password():
    settings = database.connection_settings(
        {"POSTGRES_HOST": "scopepilot-pg-ne.postgres.database.azure.com", "POSTGRES_USER": "ca-scopepilot-api"}
    )
    assert settings == {
        "host": "scopepilot-pg-ne.postgres.database.azure.com",
        "dbname": "scopepilot",
        "user": "ca-scopepilot-api",
        "sslmode": "require",
    }
    assert "password" not in settings


@pytest.mark.parametrize("env", [{}, {"POSTGRES_HOST": "h"}, {"POSTGRES_USER": "u"}])
def test_missing_settings_fail_closed(env):
    with pytest.raises(database.DatabaseConfigError):
        database.connection_settings(env)


def test_migrations_apply_in_order_once(tmp_path):
    (tmp_path / "002_b.sql").write_text("CREATE TABLE b (id int);")
    (tmp_path / "001_a.sql").write_text("CREATE TABLE a (id int);")
    (tmp_path / "notes.sql").write_text("-- not a migration")

    class Cursor:
        def __init__(self, log, done):
            self.log, self.done, self.rows = log, done, []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=None):
            self.log.append(sql if params is None else (sql, params))
            if sql.startswith("SELECT name"):
                self.rows = [(name,) for name in self.done]

        def fetchall(self):
            return self.rows

    class Connection:
        def __init__(self, done=()):
            self.log, self.done, self.commits = [], set(done), 0

        def cursor(self):
            return Cursor(self.log, self.done)

        def commit(self):
            self.commits += 1

    first = Connection()
    assert database.migrate(first, tmp_path) == ["001_a.sql", "002_b.sql"]
    assert first.commits == 1
    executed = [entry for entry in first.log if isinstance(entry, str) and entry.startswith("CREATE TABLE a")]
    assert executed and not any("notes" in str(entry) for entry in first.log)

    second = Connection(done={"001_a.sql", "002_b.sql"})
    assert database.migrate(second, tmp_path) == []
    assert not any(isinstance(entry, str) and entry.startswith(("CREATE TABLE a", "CREATE TABLE b")) for entry in second.log)


def test_applied_migrations_reads_recorded_names_only():
    class Cursor:
        def __init__(self):
            self.sql = None

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=None):
            self.sql = sql

        def fetchall(self):
            return [("001_setup_resources.sql",)]

    class Connection:
        def __init__(self):
            self.cursor_obj = Cursor()

        def cursor(self):
            return self.cursor_obj

    connection = Connection()
    assert database.applied_migrations(connection) == ["001_setup_resources.sql"]
    assert connection.cursor_obj.sql.startswith("SELECT name FROM schema_migrations")


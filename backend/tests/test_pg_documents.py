"""PostgreSQL document tests. They run only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os

import pytest

from scopepilot import database, pg_documents

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def connection():
    import psycopg

    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.documents")
    conn.commit()
    yield conn
    conn.close()


def test_create_read_update_with_version_check(connection):
    assert pg_documents.put(connection, "requests", "r1", {"status": "draft"}) == 1
    version, body = pg_documents.get(connection, "requests", "r1")
    assert (version, body) == (1, {"status": "draft"})
    assert pg_documents.put(connection, "requests", "r1", {"status": "approved"}, expected_version=1) == 2


def test_stale_writer_is_refused(connection):
    pg_documents.put(connection, "requests", "r1", {"n": 1})
    pg_documents.put(connection, "requests", "r1", {"n": 2}, expected_version=1)
    with pytest.raises(pg_documents.DocumentConflict):
        pg_documents.put(connection, "requests", "r1", {"n": 3}, expected_version=1)
    assert pg_documents.get(connection, "requests", "r1")[1] == {"n": 2}


def test_create_refuses_an_existing_key(connection):
    pg_documents.put(connection, "requests", "r1", {})
    with pytest.raises(pg_documents.DocumentConflict):
        pg_documents.put(connection, "requests", "r1", {"x": 1})


def test_keys_are_listed_per_kind_and_names_are_validated(connection):
    pg_documents.put(connection, "approvals", "a2", {})
    pg_documents.put(connection, "approvals", "a1", {})
    pg_documents.put(connection, "drafts", "d1", {})
    assert pg_documents.keys(connection, "approvals") == ["a1", "a2"]
    with pytest.raises(ValueError):
        pg_documents.get(connection, "approvals", "../etc")

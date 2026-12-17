"""PostgreSQL draft tests. They run only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os

import pytest

from scopepilot import database, drafts, pg_drafts

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def connection():
    import psycopg

    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.documents WHERE kind = 'drafts'")
    conn.commit()
    yield conn
    conn.close()


def test_save_and_reopen_send_nothing(connection):
    sent = []
    pg_drafts.save_version(connection, "pg-run-1", "offer", "Offer v1")
    assert pg_drafts.reopen(connection, "pg-run-1", "offer")["body"] == "Offer v1"
    assert sent == []


def test_versions_append_and_send_once(connection):
    sent = []
    pg_drafts.save_version(connection, "pg-run-2", "clarification", "Q1")
    pg_drafts.save_version(connection, "pg-run-2", "clarification", "Q2")
    assert pg_drafts.reopen(connection, "pg-run-2", "clarification")["version"] == 2
    record = pg_drafts.send(connection, "pg-run-2", "clarification", 1, sent.append)
    assert sent == ["Q1"] and record["sent"] is True
    with pytest.raises(drafts.DraftError):
        pg_drafts.send(connection, "pg-run-2", "clarification", 1, sent.append)
    assert sent == ["Q1"]


def test_failed_transport_leaves_version_unsent(connection):
    def failing(body):
        raise RuntimeError("provider down")

    pg_drafts.save_version(connection, "pg-run-3", "offer", "Offer")
    with pytest.raises(RuntimeError):
        pg_drafts.send(connection, "pg-run-3", "offer", 1, failing)
    assert pg_drafts.reopen(connection, "pg-run-3", "offer")["sent"] is False


def test_unknown_kind_is_refused(connection):
    with pytest.raises(drafts.DraftError):
        pg_drafts.save_version(connection, "pg-run-4", "invoice", "x")


def test_contract_text_round_trips_through_postgres(connection, tmp_path):
    from scopepilot import contract

    assert contract.has_contract(tmp_path, "pg-run-5", connection) is False
    contract.save_contract_text(connection, "pg-run-5", "# Contract")
    assert contract.has_contract(tmp_path, "pg-run-5", connection) is True
    contract.save_contract_text(connection, "pg-run-5", "# Contract v2")
    from scopepilot import pg_documents

    assert pg_documents.get(connection, "contracts", "pg-run-5")[1] == {"document": "# Contract v2"}

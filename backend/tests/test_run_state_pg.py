"""Run state round-trip in PostgreSQL. Runs only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os
import uuid

import pytest

from scopepilot import api, database

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def database_state(monkeypatch):
    import psycopg

    def connect():
        return psycopg.connect(DSN)

    monkeypatch.setattr(database, "connect", connect)
    monkeypatch.setenv("RUN_STATE_BACKEND", "postgres")
    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.documents WHERE kind = 'runs'")
    conn.commit()
    conn.close()


def test_saved_state_loads_back_and_is_listed(database_state):
    run_id = str(uuid.uuid4())
    api._save({"id": run_id, "status": "queued", "lineage_id": run_id})
    assert api._load(run_id)["status"] == "queued"
    states = api._all_states()
    assert [state["id"] for state in states] == [run_id]


def test_resaving_replaces_the_state(database_state):
    run_id = str(uuid.uuid4())
    api._save({"id": run_id, "status": "queued"})
    api._save({"id": run_id, "status": "done"})
    assert api._load(run_id)["status"] == "done"


def test_unknown_run_is_404(database_state):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        api._load(str(uuid.uuid4()))
    assert error.value.status_code == 404

"""PostgreSQL checkpoint tests. They run only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os

import pytest

from scopepilot import database, pg_checkpoints
from scopepilot.stage_checkpoints import CheckpointConflict

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def connection():
    import psycopg

    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.stage_checkpoints")
    conn.commit()
    yield conn
    conn.close()


def test_commit_then_resume_skips_committed_stages(connection):
    stages = ["meeting", "scope", "architect"]
    assert pg_checkpoints.next_stage(connection, "run-1", stages) == "meeting"
    assert pg_checkpoints.commit(connection, "run-1", "meeting", {"notes": "a"})
    assert pg_checkpoints.next_stage(connection, "run-1", stages) == "scope"
    assert pg_checkpoints.committed(connection, "run-1", "meeting") == {"notes": "a"}


def test_identical_recommit_is_a_noop_and_different_output_conflicts(connection):
    assert pg_checkpoints.commit(connection, "run-1", "scope", {"items": 2})
    assert not pg_checkpoints.commit(connection, "run-1", "scope", {"items": 2})
    with pytest.raises(CheckpointConflict):
        pg_checkpoints.commit(connection, "run-1", "scope", {"items": 3})
    assert pg_checkpoints.committed(connection, "run-1", "scope") == {"items": 2}


def test_runs_are_isolated(connection):
    assert pg_checkpoints.commit(connection, "run-1", "scope", {"items": 1})
    assert pg_checkpoints.committed(connection, "run-2", "scope") is None


def test_invalid_stage_names_are_rejected(connection):
    with pytest.raises(ValueError):
        pg_checkpoints.commit(connection, "run-1", "bad-name", {})


def test_run_checkpoints_adapter_matches_the_file_store_interface(connection):
    store = pg_checkpoints.RunCheckpoints(connection, "run-9")
    assert store.next_stage(["a_1", "b_2"]) == "a_1"
    assert store.commit("a_1", {"x": 1})
    assert store.committed("a_1") == {"x": 1}
    assert store.next_stage(["a_1", "b_2"]) == "b_2"

"""PostgreSQL stage worker tests. They run only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os

import pytest

from scopepilot import database, lease_store, pg_checkpoints, pg_stage_worker
from scopepilot.stage_worker import LeaseHeld

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")
STAGES = ["meeting", "scope", "architect"]


@pytest.fixture()
def connection():
    import psycopg

    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.stage_checkpoints")
        cursor.execute("DELETE FROM runs.leases")
    conn.commit()
    yield conn
    conn.close()


def test_runs_every_stage_in_order_and_releases_the_lease(connection):
    calls = []

    def runner(stage, previous):
        calls.append(stage)
        return {"stage": stage}

    executed = pg_stage_worker.run_stages(connection, "run-1", STAGES, runner, "worker-a")
    assert executed == STAGES == calls
    assert lease_store.claim(connection, "run-1", "worker-b", 60)


def test_second_worker_is_refused_while_the_lease_is_held(connection):
    assert lease_store.claim(connection, "run-1", "worker-a", 60)
    with pytest.raises(LeaseHeld):
        pg_stage_worker.run_stages(connection, "run-1", STAGES, lambda s, p: {}, "worker-b")


def test_crash_mid_stage_resumes_at_the_uncommitted_stage(connection):
    def crashing(stage, previous):
        if stage == "scope":
            raise RuntimeError("worker died")
        return {"stage": stage}

    with pytest.raises(RuntimeError):
        pg_stage_worker.run_stages(connection, "run-1", STAGES, crashing, "worker-a")
    assert pg_checkpoints.committed(connection, "run-1", "meeting") == {"stage": "meeting"}
    assert pg_checkpoints.committed(connection, "run-1", "scope") is None

    reran = []

    def runner(stage, previous):
        reran.append(stage)
        return {"stage": stage}

    executed = pg_stage_worker.run_stages(connection, "run-1", STAGES, runner, "worker-b")
    assert executed == ["scope", "architect"] == reran

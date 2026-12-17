"""PostgreSQL lease tests. They run only when SCOPEPILOT_TEST_PG_DSN points at a disposable database."""

import os

import pytest

from scopepilot import database, lease_store

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def connection():
    import psycopg

    conn = psycopg.connect(DSN)
    database.migrate(conn)
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM runs.leases")
    conn.commit()
    yield conn
    conn.close()


def test_only_one_owner_claims_a_run(connection):
    assert lease_store.claim(connection, "run-1", "worker-a", 60)
    assert not lease_store.claim(connection, "run-1", "worker-b", 60)


def test_different_runs_do_not_block_each_other(connection):
    assert lease_store.claim(connection, "run-1", "worker-a", 60)
    assert lease_store.claim(connection, "run-2", "worker-b", 60)


def test_expired_lease_can_be_taken_over(connection):
    assert lease_store.claim(connection, "run-1", "worker-a", 0)
    assert lease_store.claim(connection, "run-1", "worker-b", 60)
    assert not lease_store.renew(connection, "run-1", "worker-a", 60)


def test_only_the_owner_can_renew_or_release(connection):
    assert lease_store.claim(connection, "run-1", "worker-a", 60)
    assert lease_store.renew(connection, "run-1", "worker-a", 60)
    assert not lease_store.renew(connection, "run-1", "worker-b", 60)
    assert not lease_store.release(connection, "run-1", "worker-b")
    assert lease_store.release(connection, "run-1", "worker-a")
    assert lease_store.claim(connection, "run-1", "worker-b", 60)

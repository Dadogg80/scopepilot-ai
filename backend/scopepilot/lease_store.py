"""PostgreSQL run leases for the durable stage worker.

A claim is one atomic INSERT ... ON CONFLICT statement: it succeeds when the run has no lease
or when the existing lease has expired. Renewal and release only apply to the owner that holds
the lease, so a worker that lost its lease cannot extend or delete the new owner's lease.
Times come from the database clock, so workers on different hosts agree on expiry.
"""

from __future__ import annotations


def claim(connection, run_id: str, owner: str, lease_seconds: float = 60.0) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO runs.leases (run_id, owner, expires_at) "
            "VALUES (%s, %s, now() + make_interval(secs => %s)) "
            "ON CONFLICT (run_id) DO UPDATE "
            "SET owner = EXCLUDED.owner, expires_at = EXCLUDED.expires_at "
            "WHERE runs.leases.expires_at <= now() "
            "RETURNING owner",
            (run_id, owner, lease_seconds),
        )
        claimed = cursor.fetchone() is not None
    connection.commit()
    return claimed


def renew(connection, run_id: str, owner: str, lease_seconds: float = 60.0) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE runs.leases SET expires_at = now() + make_interval(secs => %s) "
            "WHERE run_id = %s AND owner = %s AND expires_at > now() RETURNING 1",
            (lease_seconds, run_id, owner),
        )
        renewed = cursor.fetchone() is not None
    connection.commit()
    return renewed


def release(connection, run_id: str, owner: str) -> bool:
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM runs.leases WHERE run_id = %s AND owner = %s RETURNING 1", (run_id, owner))
        released = cursor.fetchone() is not None
    connection.commit()
    return released

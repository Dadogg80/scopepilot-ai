-- Run leases for the durable stage worker. One row per run; a lease held by a dead worker
-- expires and can be claimed by another worker in a single atomic statement.
BEGIN;
CREATE SCHEMA IF NOT EXISTS runs;
REVOKE ALL ON SCHEMA runs FROM PUBLIC;
CREATE TABLE IF NOT EXISTS runs.leases (
    run_id text PRIMARY KEY,
    owner text NOT NULL,
    expires_at timestamptz NOT NULL
);
COMMIT;

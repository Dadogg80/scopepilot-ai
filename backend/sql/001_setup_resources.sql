-- Applied once by the migration runner (scopepilot.database.migrate) at API startup when POSTGRES_MIGRATE_ON_STARTUP=true.
BEGIN;
CREATE SCHEMA IF NOT EXISTS setup;
REVOKE ALL ON SCHEMA setup FROM PUBLIC;

CREATE TABLE IF NOT EXISTS setup.approvals (
    workspace_id text NOT NULL,
    id uuid NOT NULL,
    receipt text NOT NULL CHECK (receipt ~ '^[0-9a-f]{64}$'),
    approved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id,id)
);
CREATE TABLE IF NOT EXISTS setup.resource_costs (
    workspace_id text NOT NULL,
    id uuid NOT NULL,
    approval_id uuid NOT NULL,
    profile jsonb NOT NULL CHECK (jsonb_typeof(profile) = 'object'),
    PRIMARY KEY (workspace_id,id),
    FOREIGN KEY (workspace_id,approval_id) REFERENCES setup.approvals (workspace_id,id)
);
REVOKE ALL ON ALL TABLES IN SCHEMA setup FROM PUBLIC;
COMMIT;

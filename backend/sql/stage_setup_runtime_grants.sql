-- Run as the existing authorised DBA, through psql, after creating setup_test,
-- applying 001 there, and binding setup_stage_runtime to the dedicated
-- staging managed identity. Never run against the production database.
\set ON_ERROR_STOP on

BEGIN;
DO $$
BEGIN
    IF current_database() <> 'setup_test' THEN
        RAISE EXCEPTION 'The staging grants may run only in setup_test';
    END IF;

    IF to_regclass('setup.approvals') IS NULL OR to_regclass('setup.resource_costs') IS NULL THEN
        RAISE EXCEPTION 'Apply the Setup schema migration first';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'setup_stage_runtime' AND rolcanlogin
          AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'Create the dedicated, non-admin Entra staging login first';
    END IF;

    IF pg_has_role('setup_stage_runtime', 'azure_pg_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'The staging identity must not be a database administrator';
    END IF;
END $$;

REVOKE ALL ON DATABASE setup_test FROM PUBLIC, setup_stage_runtime;
REVOKE ALL ON SCHEMA public FROM PUBLIC, setup_stage_runtime;
REVOKE ALL ON SCHEMA setup FROM PUBLIC, setup_stage_runtime;
REVOKE ALL ON ALL TABLES IN SCHEMA setup FROM PUBLIC, setup_stage_runtime;
GRANT CONNECT ON DATABASE setup_test TO setup_stage_runtime;
GRANT USAGE ON SCHEMA setup TO setup_stage_runtime;
GRANT SELECT, INSERT ON setup.approvals, setup.resource_costs TO setup_stage_runtime;
COMMIT;

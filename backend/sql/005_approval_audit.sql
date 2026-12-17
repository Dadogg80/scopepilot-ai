-- Append-only approval audit records (the database counterpart of audit.jsonl).
BEGIN;
CREATE TABLE IF NOT EXISTS runs.audit_log (
    id bigserial PRIMARY KEY,
    body jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
COMMIT;

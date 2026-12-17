-- JSON documents for run state (requests, approvals, drafts) with the same keys the file store uses.
-- Writes replace a document atomically; a version column lets callers detect concurrent changes.
BEGIN;
CREATE TABLE IF NOT EXISTS runs.documents (
    kind text NOT NULL,
    key text NOT NULL,
    version integer NOT NULL DEFAULT 1,
    body jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, key)
);
COMMIT;

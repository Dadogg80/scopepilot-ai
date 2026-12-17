-- Committed stage outputs for durable runs. A stage is written once; the same stage with
-- different content is a conflict and is never overwritten.
BEGIN;
CREATE TABLE IF NOT EXISTS runs.stage_checkpoints (
    run_id text NOT NULL,
    stage text NOT NULL,
    sha256 text NOT NULL,
    output jsonb NOT NULL,
    committed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, stage)
);
COMMIT;

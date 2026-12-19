-- A failed pre-admission attempt stays in the rate window, but releases its unique key.
ALTER TABLE ai_request MODIFY COLUMN idempotency_key VARCHAR(128) NULL;
UPDATE ai_request SET idempotency_key=NULL
WHERE state='FAILED' AND turn_version IS NULL AND claimed_at IS NULL;

-- The estimate bounds new reservations, never a bill that has already been incurred.
ALTER TABLE ai_reconciliation
    DROP CHECK ai_reconciliation_chk_1,
    ADD CONSTRAINT chk_reconciliation_usage CHECK (input_tokens >= 0 AND output_tokens >= 0);

-- Serialize short retention batches independently of admission and provider network I/O.
CREATE TABLE ai_cleanup_gate (
    gate_id TINYINT NOT NULL PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO ai_cleanup_gate VALUES (1);

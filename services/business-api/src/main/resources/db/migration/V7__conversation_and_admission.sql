CREATE TABLE conversation (
    id CHAR(36) PRIMARY KEY,
    user_id BIGINT NOT NULL,
    title VARCHAR(120) NOT NULL,
    version BIGINT NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    expires_at DATETIME(6) NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id),
    KEY idx_conversation_owner (user_id, created_at, id),
    KEY idx_conversation_expiry (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- Only admission takes this lock. The ledger below is the source of both active slots
-- and daily charges, so no replica can drift from a separate mutable counter.
CREATE TABLE admission_gate (
    gate_id TINYINT NOT NULL PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO admission_gate VALUES (1);

CREATE TABLE ai_request (
    id CHAR(36) PRIMARY KEY,
    user_id BIGINT NOT NULL,
    session_id CHAR(36) NOT NULL,
    conversation_id CHAR(36) NOT NULL,
    turn_version BIGINT,
    idempotency_key VARCHAR(128) NOT NULL,
    payload_hash CHAR(64) NOT NULL,
    provider VARCHAR(32) NOT NULL,
    state VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    error_code VARCHAR(64),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    deadline DATETIME(6) NOT NULL,
    claimed_at DATETIME(6),
    bucket_date DATE,
    reserved_tokens INT,
    input_tokens INT,
    output_tokens INT,
    reconcile BOOLEAN NOT NULL DEFAULT FALSE,
    message_text TEXT,
    candidate_snapshot JSON,
    result_json JSON,
    FOREIGN KEY (user_id) REFERENCES users(id),
    UNIQUE KEY uk_ai_key (user_id, idempotency_key),
    UNIQUE KEY uk_ai_turn (conversation_id, turn_version),
    KEY idx_ai_rate (user_id, created_at),
    KEY idx_ai_bucket (bucket_date, user_id),
    KEY idx_ai_state (state, deadline),
    KEY idx_ai_reconcile (reconcile, user_id),
    KEY idx_ai_retention (created_at),
    CHECK (state IN ('PENDING','ADMITTED','RUNNING','COMPLETED','FAILED','CANCELLED')),
    CHECK ((input_tokens IS NULL AND output_tokens IS NULL)
        OR (input_tokens >= 0 AND output_tokens >= 0 AND claimed_at IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

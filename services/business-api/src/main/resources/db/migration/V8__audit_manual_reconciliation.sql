-- A late automatic usage callback is preferred. Manual reconciliation requires
-- a distinct, non-content evidence reference and the authenticated administrator.
CREATE TABLE ai_reconciliation (
    request_id CHAR(36) PRIMARY KEY,
    actor_id BIGINT NOT NULL,
    evidence_ref VARCHAR(128) NOT NULL,
    input_tokens INT NOT NULL,
    output_tokens INT NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    FOREIGN KEY (actor_id) REFERENCES users(id),
    FOREIGN KEY (request_id) REFERENCES ai_request(id) ON DELETE CASCADE,
    CHECK (input_tokens BETWEEN 0 AND 6000 AND output_tokens BETWEEN 0 AND 1000)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

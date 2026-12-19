-- Forward-only migration (V1-V9 remain untouched):
-- Adds provenance and content-fingerprint columns to facet_verification plus a
-- release-scoped reverification queue so unchanged variants carry human verifications
-- across catalog releases safely while text changes or new risk signals require re-review.

ALTER TABLE facet_verification
    ADD COLUMN source_release_id VARCHAR(64) NULL,
    ADD COLUMN content_fingerprint CHAR(64) NULL,
    ADD CONSTRAINT fk_fv_source_release FOREIGN KEY (source_release_id) REFERENCES catalog_release(release_id);

CREATE TABLE facet_reverification_queue (
    release_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) COLLATE utf8mb4_0900_bin NOT NULL,
    variant_key VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL,
    attr_key VARCHAR(48) COLLATE utf8mb4_0900_bin NOT NULL,
    previous_release_id VARCHAR(64) NOT NULL,
    previous_verified_value VARCHAR(20) NOT NULL,
    invalidation_reason VARCHAR(48) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    resolved_at DATETIME(6) NULL,
    resolved_by VARCHAR(64) NULL,
    PRIMARY KEY (release_id, dish_id, variant_key, attr_key),
    KEY idx_frq_release_status (release_id, status),
    CONSTRAINT chk_frq_status CHECK (status IN ('PENDING', 'RESOLVED')),
    CONSTRAINT chk_frq_reason CHECK (invalidation_reason IN (
        'CONTENT_CHANGED', 'NEW_RISK_SIGNAL', 'NEW_CONFLICT'
    )),
    FOREIGN KEY (release_id) REFERENCES catalog_release(release_id),
    FOREIGN KEY (previous_release_id) REFERENCES catalog_release(release_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

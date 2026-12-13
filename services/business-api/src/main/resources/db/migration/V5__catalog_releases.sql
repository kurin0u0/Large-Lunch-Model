-- Real imports combine Google Maps and Uber Eats evidence (including cross-channel facets).
-- Gate the entire projection on both policies until records can be traced more narrowly.
ALTER TABLE prices ALTER COLUMN price_condition SET DEFAULT 'UNKNOWN',
    ADD CONSTRAINT chk_prices_condition CHECK (price_condition IN ('UNKNOWN','STANDARD','GUEST','TIME_WINDOW','MEMBER_ONLY','PROMO'));

CREATE TABLE source_policy (
    channel VARCHAR(32) PRIMARY KEY,
    storage_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    display_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    llm_processing_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    expires_at DATETIME(6),
    evidence_ref VARCHAR(256),
    revision BIGINT NOT NULL DEFAULT 1,
    CONSTRAINT chk_policy_flags CHECK (
        storage_allowed IN ('UNKNOWN','ALLOWED','DENIED') AND
        display_allowed IN ('UNKNOWN','ALLOWED','DENIED') AND
        llm_processing_allowed IN ('UNKNOWN','ALLOWED','DENIED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT INTO source_policy(channel) VALUES ('GOOGLE_MAPS'),('UBER_EATS');

CREATE TABLE catalog_release (
    release_id VARCHAR(64) PRIMARY KEY,
    snapshot_hash CHAR(64) NOT NULL,
    rules_version VARCHAR(100) NOT NULL,
    expected_restaurants INT NOT NULL,
    expected_offers INT NOT NULL,
    is_synthetic TINYINT NOT NULL DEFAULT 0,
    status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    manifest_hash CHAR(64),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    CONSTRAINT chk_release_status CHECK (status IN ('DRAFT','VALIDATED','REVIEWED','PUBLISHED','ARCHIVED','WITHDRAWN','REJECTED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

ALTER TABLE catalog_state ADD COLUMN active_release_id VARCHAR(64),
    ADD CONSTRAINT fk_state_release FOREIGN KEY (active_release_id) REFERENCES catalog_release(release_id);

CREATE TABLE catalog_chunk (
    release_id VARCHAR(64) NOT NULL,
    chunk_index INT NOT NULL,
    content_hash CHAR(64) NOT NULL,
    PRIMARY KEY (release_id, chunk_index),
    FOREIGN KEY (release_id) REFERENCES catalog_release(release_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE catalog_venue (
    release_id VARCHAR(64) NOT NULL,
    restaurant_id VARCHAR(64) NOT NULL,
    profile JSON NOT NULL,
    PRIMARY KEY (release_id, restaurant_id),
    FOREIGN KEY (release_id) REFERENCES catalog_release(release_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Scalar columns cover indexed predicates. The immutable JSON holds display data and sparse facets.
CREATE TABLE catalog_offer (
    release_id VARCHAR(64) NOT NULL,
    restaurant_id VARCHAR(64) NOT NULL,
    price_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NOT NULL,
    variant_key VARCHAR(128) NOT NULL,
    channel VARCHAR(32) NOT NULL,
    dish_type VARCHAR(32) NOT NULL,
    price_status VARCHAR(32) NOT NULL,
    price_cents INT,
    eligible_from SMALLINT,
    eligible_until SMALLINT,
    observed_at DATETIME(6) NOT NULL,
    fresh_until DATETIME(6),
    payload JSON NOT NULL,
    PRIMARY KEY (release_id, price_id),
    KEY idx_catalog_menu (release_id, restaurant_id, channel, dish_type),
    KEY idx_catalog_dish (release_id, dish_id, variant_key),
    KEY idx_catalog_budget (release_id, channel, price_cents),
    CONSTRAINT chk_catalog_offer_amount CHECK (price_cents >= 0 AND
        (price_status != 'VALID' OR (price_cents IS NOT NULL AND price_cents > 0))),
    CONSTRAINT chk_catalog_window CHECK ((eligible_from IS NULL AND eligible_until IS NULL)
        OR (eligible_from IS NOT NULL AND eligible_until IS NOT NULL
        AND eligible_from >= 0 AND eligible_until <= 1440 AND eligible_from < eligible_until)),
    FOREIGN KEY (release_id,restaurant_id) REFERENCES catalog_venue(release_id,restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE facet_verification (
    release_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NOT NULL,
    variant_key VARCHAR(128) NOT NULL,
    attr_key VARCHAR(48) NOT NULL,
    verified_value VARCHAR(20) NOT NULL,
    verified_by VARCHAR(64) NOT NULL,
    verified_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    evidence_ref VARCHAR(256) NOT NULL,
    PRIMARY KEY (release_id, dish_id, variant_key, attr_key),
    FOREIGN KEY (release_id) REFERENCES catalog_release(release_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE catalog_audit (
    event_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    actor VARCHAR(64) NOT NULL,
    action_type VARCHAR(32) NOT NULL,
    target_id VARCHAR(64) NOT NULL,
    detail VARCHAR(512) NOT NULL,
    occurred_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_catalog_audit (target_id, event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Flyway V1: Core Catalog, Source Provenance, Ingestion & Audit Schema
-- Aligned with docs/data-requirements.md (v0.3) and tech-stack-requirements.md (v0.4)
-- MySQL 8.0 / 8.4 | utf8mb4 | UTC DATETIME(6) | DECIMAL(12,2) AUD

CREATE TABLE IF NOT EXISTS catalog_state (
    state_id TINYINT NOT NULL PRIMARY KEY,
    catalog_revision BIGINT NOT NULL DEFAULT 1,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT INTO catalog_state (state_id, catalog_revision)
VALUES (1, 1)
ON DUPLICATE KEY UPDATE state_id = state_id;

CREATE TABLE IF NOT EXISTS source (
    source_id VARCHAR(64) NOT NULL PRIMARY KEY,
    source_type VARCHAR(32) NOT NULL COMMENT 'MERCHANT_UPLOAD, MERCHANT_WEBSITE, PARTNER_API, PUBLIC_WEB_SCRAPE',
    provider VARCHAR(64) NOT NULL COMMENT 'GOOGLE_MAPS, UBER_EATS, DOORDASH, HUNGRYPANDA, MERCHANT_DIRECT',
    terms_url VARCHAR(512) NULL,
    terms_checked_at DATETIME(6) NULL,
    permission_evidence_ref VARCHAR(512) NULL,
    fetch_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'ALLOWED, DENIED, UNKNOWN',
    storage_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'ALLOWED, DENIED, UNKNOWN',
    display_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'ALLOWED, DENIED, UNKNOWN',
    llm_processing_allowed VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'ALLOWED, DENIED, UNKNOWN',
    retention_policy VARCHAR(255) NULL,
    expires_at DATETIME(6) NULL,
    attribution_rules TEXT NULL,
    redistribution_allowed TINYINT(1) NOT NULL DEFAULT 0,
    allowed_fields_json JSON NULL,
    redacted_fields_json JSON NULL,
    refresh_policy VARCHAR(128) NULL,
    owner VARCHAR(128) NOT NULL DEFAULT 'local-operator',
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE, PAUSED, REVOKED',
    revision INT NOT NULL DEFAULT 1,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    KEY idx_source_provider_status (provider, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS source_record (
    source_record_id VARCHAR(64) NOT NULL PRIMARY KEY,
    source_id VARCHAR(64) NOT NULL,
    external_id VARCHAR(255) NULL,
    source_url VARCHAR(1024) NULL,
    observed_at DATETIME(6) NOT NULL,
    received_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    content_sha256 CHAR(64) NOT NULL,
    object_key VARCHAR(512) NULL,
    local_rel_path VARCHAR(512) NULL,
    parser_version VARCHAR(64) NOT NULL DEFAULT 'v1',
    metadata_json JSON NULL,
    delete_after DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_sr_source_external (source_id, external_id),
    KEY idx_sr_observed (observed_at),
    KEY idx_sr_sha (content_sha256),
    CONSTRAINT fk_sr_source FOREIGN KEY (source_id) REFERENCES source(source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS restaurant (
    restaurant_id VARCHAR(64) NOT NULL PRIMARY KEY,
    name_original VARCHAR(255) NOT NULL,
    name_en VARCHAR(255) NULL,
    aliases_json JSON NULL,
    description TEXT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    KEY idx_restaurant_name (name_original)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS branch (
    branch_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    name_original VARCHAR(255) NOT NULL,
    name_en VARCHAR(255) NULL,
    aliases_json JSON NULL,
    area_id VARCHAR(64) NOT NULL DEFAULT 'sydney_kingsford',
    suburb VARCHAR(128) NOT NULL DEFAULT 'Kingsford',
    state VARCHAR(32) NOT NULL DEFAULT 'NSW',
    postcode VARCHAR(16) NOT NULL DEFAULT '2032',
    country VARCHAR(64) NOT NULL DEFAULT 'Australia',
    address_full VARCHAR(512) NULL,
    timezone VARCHAR(64) NOT NULL DEFAULT 'Australia/Sydney',
    latitude DECIMAL(10,7) NULL,
    longitude DECIMAL(10,7) NULL,
    coord_source VARCHAR(64) NULL,
    location POINT SRID 4326 NULL,
    venue_type VARCHAR(64) NOT NULL DEFAULT 'restaurant',
    cuisine_tags_json JSON NULL,
    phone VARCHAR(64) NULL,
    website_url VARCHAR(1024) NULL,
    google_maps_url VARCHAR(1024) NULL,
    opening_hours_json JSON NULL,
    dine_in_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'SUPPORTED, UNSUPPORTED, UNKNOWN',
    delivery_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'SUPPORTED, UNSUPPORTED, UNKNOWN',
    pickup_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'SUPPORTED, UNSUPPORTED, UNKNOWN',
    price_level VARCHAR(32) NULL,
    business_status VARCHAR(32) NOT NULL DEFAULT 'OPERATIONAL',
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT' COMMENT 'DRAFT, REVIEWED, PUBLISHED, WITHDRAWN',
    freshness_state VARCHAR(16) NOT NULL DEFAULT 'FRESH' COMMENT 'FRESH, STALE, UNKNOWN',
    observed_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    KEY idx_branch_restaurant (restaurant_id),
    KEY idx_branch_area_suburb (area_id, suburb, postcode),
    KEY idx_branch_lat_lng (latitude, longitude),
    KEY idx_branch_venue_workflow (venue_type, workflow_state),
    CONSTRAINT fk_branch_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurant(restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dish (
    dish_id VARCHAR(64) NOT NULL PRIMARY KEY,
    name_original VARCHAR(255) NOT NULL,
    name_en VARCHAR(255) NULL,
    category VARCHAR(128) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    KEY idx_dish_name (name_original)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS menu_item (
    menu_item_id VARCHAR(64) NOT NULL PRIMARY KEY,
    branch_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NULL,
    name_original VARCHAR(255) NOT NULL,
    name_en VARCHAR(255) NULL,
    aliases_json JSON NULL,
    category_name VARCHAR(255) NULL,
    normalized_key VARCHAR(255) NOT NULL COMMENT 'Deterministic normalized name+category key within branch',
    current_revision_id VARCHAR(64) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_menu_item_branch_key (branch_id, normalized_key),
    KEY idx_menu_item_branch (branch_id),
    KEY idx_menu_item_dish (dish_id),
    CONSTRAINT fk_menu_item_branch FOREIGN KEY (branch_id) REFERENCES branch(branch_id),
    CONSTRAINT fk_menu_item_dish FOREIGN KEY (dish_id) REFERENCES dish(dish_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS menu_item_revision (
    menu_item_revision_id VARCHAR(64) NOT NULL PRIMARY KEY,
    menu_item_id VARCHAR(64) NOT NULL,
    revision_no INT NOT NULL DEFAULT 1,
    name_original VARCHAR(255) NOT NULL,
    name_en VARCHAR(255) NULL,
    category_name VARCHAR(255) NULL,
    description TEXT NULL,
    dietary_facts_json JSON NULL COMMENT 'Tri-state facts: CONFIRMED_PRESENT, CONFIRMED_ABSENT, UNKNOWN',
    allergen_facts_json JSON NULL COMMENT 'Tri-state facts: CONFIRMED_PRESENT, CONFIRMED_ABSENT, UNKNOWN',
    image_url VARCHAR(1024) NULL,
    local_image_path VARCHAR(512) NULL,
    source_record_id VARCHAR(64) NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    observed_at DATETIME(6) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_mir_item_rev (menu_item_id, revision_no),
    KEY idx_mir_item_sha (menu_item_id, content_sha256),
    CONSTRAINT fk_mir_item FOREIGN KEY (menu_item_id) REFERENCES menu_item(menu_item_id),
    CONSTRAINT fk_mir_sr FOREIGN KEY (source_record_id) REFERENCES source_record(source_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS offer (
    offer_id VARCHAR(64) NOT NULL PRIMARY KEY,
    menu_item_id VARCHAR(64) NOT NULL,
    branch_id VARCHAR(64) NOT NULL,
    channel VARCHAR(32) NOT NULL COMMENT 'GOOGLE_MAPS, MERCHANT_DIRECT, UBER_EATS, DOORDASH, HUNGRYPANDA',
    fulfillment_type VARCHAR(16) NOT NULL COMMENT 'DINE_IN, PICKUP, DELIVERY',
    variant_key VARCHAR(128) NOT NULL DEFAULT 'REGULAR',
    variant_label VARCHAR(255) NULL,
    external_item_id VARCHAR(255) NULL,
    current_offer_version_id VARCHAR(64) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_offer_identity (menu_item_id, channel, fulfillment_type, variant_key),
    KEY idx_offer_branch_channel (branch_id, channel, fulfillment_type),
    CONSTRAINT fk_offer_menu_item FOREIGN KEY (menu_item_id) REFERENCES menu_item(menu_item_id),
    CONSTRAINT fk_offer_branch FOREIGN KEY (branch_id) REFERENCES branch(branch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS offer_version (
    offer_version_id VARCHAR(64) NOT NULL PRIMARY KEY,
    offer_id VARCHAR(64) NOT NULL,
    version_no INT NOT NULL DEFAULT 1,
    base_price DECIMAL(12,2) NULL,
    currency CHAR(3) NOT NULL DEFAULT 'AUD',
    tax_status VARCHAR(16) NOT NULL DEFAULT 'INCLUSIVE' COMMENT 'INCLUSIVE, EXCLUSIVE, UNKNOWN',
    budget_scope VARCHAR(32) NOT NULL DEFAULT 'MENU_SUBTOTAL',
    option_groups_json JSON NULL,
    availability VARCHAR(16) NOT NULL DEFAULT 'AVAILABLE' COMMENT 'AVAILABLE, UNAVAILABLE, UNKNOWN',
    availability_evidence_type VARCHAR(32) NOT NULL DEFAULT 'LISTED_ON_MENU',
    delivery_fee DECIMAL(12,2) NULL COMMENT 'NULL = UNKNOWN, never 0.00 unless explicitly free',
    service_fee DECIMAL(12,2) NULL COMMENT 'NULL = UNKNOWN',
    excluded_fees_json JSON NULL,
    source_record_id VARCHAR(64) NOT NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    freshness_state VARCHAR(16) NOT NULL DEFAULT 'FRESH',
    observed_at DATETIME(6) NOT NULL,
    valid_until DATETIME(6) NULL,
    content_sha256 CHAR(64) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_ov_offer_ver (offer_id, version_no),
    KEY idx_ov_offer_sha (offer_id, content_sha256),
    KEY idx_ov_price (base_price, currency),
    CONSTRAINT chk_ov_base_price CHECK (base_price IS NULL OR base_price >= 0.00),
    CONSTRAINT fk_ov_offer FOREIGN KEY (offer_id) REFERENCES offer(offer_id),
    CONSTRAINT fk_ov_sr FOREIGN KEY (source_record_id) REFERENCES source_record(source_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS menu_snapshot (
    menu_snapshot_id VARCHAR(64) NOT NULL PRIMARY KEY,
    branch_id VARCHAR(64) NOT NULL,
    channel VARCHAR(32) NOT NULL,
    fulfillment_type VARCHAR(16) NOT NULL,
    snapshot_version INT NOT NULL DEFAULT 1,
    is_current TINYINT(1) NOT NULL DEFAULT 1,
    source_record_id VARCHAR(64) NOT NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    freshness_state VARCHAR(16) NOT NULL DEFAULT 'FRESH',
    observed_at DATETIME(6) NOT NULL,
    published_at DATETIME(6) NULL,
    withdrawn_at DATETIME(6) NULL,
    withdraw_reason VARCHAR(512) NULL,
    item_count INT NOT NULL DEFAULT 0,
    has_structured_menu TINYINT(1) NOT NULL DEFAULT 0,
    menu_image_count INT NOT NULL DEFAULT 0,
    manifest_sha256 CHAR(64) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_ms_scope_ver (branch_id, channel, fulfillment_type, snapshot_version),
    KEY idx_ms_current (branch_id, channel, fulfillment_type, is_current),
    CONSTRAINT fk_ms_branch FOREIGN KEY (branch_id) REFERENCES branch(branch_id),
    CONSTRAINT fk_ms_sr FOREIGN KEY (source_record_id) REFERENCES source_record(source_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS menu_snapshot_entry (
    snapshot_entry_id VARCHAR(64) NOT NULL PRIMARY KEY,
    menu_snapshot_id VARCHAR(64) NOT NULL,
    menu_item_id VARCHAR(64) NOT NULL,
    menu_item_revision_id VARCHAR(64) NOT NULL,
    offer_id VARCHAR(64) NOT NULL,
    offer_version_id VARCHAR(64) NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    UNIQUE KEY uq_mse_snapshot_offer (menu_snapshot_id, offer_id),
    CONSTRAINT fk_mse_snapshot FOREIGN KEY (menu_snapshot_id) REFERENCES menu_snapshot(menu_snapshot_id),
    CONSTRAINT fk_mse_item FOREIGN KEY (menu_item_id) REFERENCES menu_item(menu_item_id),
    CONSTRAINT fk_mse_mir FOREIGN KEY (menu_item_revision_id) REFERENCES menu_item_revision(menu_item_revision_id),
    CONSTRAINT fk_mse_offer FOREIGN KEY (offer_id) REFERENCES offer(offer_id),
    CONSTRAINT fk_mse_ov FOREIGN KEY (offer_version_id) REFERENCES offer_version(offer_version_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS external_mapping (
    mapping_id VARCHAR(64) NOT NULL PRIMARY KEY,
    provider VARCHAR(64) NOT NULL COMMENT 'GOOGLE_MAPS, UBER_EATS, DOORDASH, HUNGRYPANDA',
    external_entity_type VARCHAR(32) NOT NULL COMMENT 'BRANCH, MENU_ITEM, OFFER',
    external_id VARCHAR(255) NOT NULL,
    branch_scope_id VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'Empty for branch-level mappings; branch_id for item-level mappings',
    internal_entity_type VARCHAR(32) NOT NULL COMMENT 'BRANCH, MENU_ITEM, OFFER',
    internal_entity_id VARCHAR(64) NOT NULL,
    external_url VARCHAR(1024) NULL,
    external_name VARCHAR(255) NULL,
    confidence DECIMAL(4,3) NOT NULL DEFAULT 1.000,
    review_status VARCHAR(24) NOT NULL DEFAULT 'AUTO_MATCHED' COMMENT 'AUTO_MATCHED, VERIFIED, NEEDS_REVIEW, UNRESOLVED',
    evidence_json JSON NULL,
    source_record_id VARCHAR(64) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_ext_mapping (provider, external_entity_type, external_id, branch_scope_id),
    KEY idx_ext_mapping_internal (internal_entity_type, internal_entity_id),
    CONSTRAINT fk_em_sr FOREIGN KEY (source_record_id) REFERENCES source_record(source_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS field_evidence (
    evidence_id VARCHAR(64) NOT NULL PRIMARY KEY,
    entity_type VARCHAR(32) NOT NULL,
    entity_revision_id VARCHAR(64) NOT NULL,
    field_path VARCHAR(128) NOT NULL,
    source_record_id VARCHAR(64) NOT NULL,
    locator VARCHAR(255) NULL,
    extraction_method VARCHAR(64) NOT NULL DEFAULT 'PLAYWRIGHT_DOM',
    evidence_type VARCHAR(24) NOT NULL DEFAULT 'OBSERVED' COMMENT 'OBSERVED, MERCHANT_CONFIRMED, INFERRED',
    confidence DECIMAL(4,3) NOT NULL DEFAULT 1.000,
    reviewer VARCHAR(128) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_fe_entity (entity_type, entity_revision_id, field_path),
    CONSTRAINT fk_fe_sr FOREIGN KEY (source_record_id) REFERENCES source_record(source_record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ingestion_batch (
    batch_id VARCHAR(64) NOT NULL PRIMARY KEY,
    source_id VARCHAR(64) NOT NULL,
    branch_id VARCHAR(64) NULL,
    channel VARCHAR(32) NOT NULL,
    fulfillment_type VARCHAR(16) NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    schema_version VARCHAR(16) NOT NULL DEFAULT '1',
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN' COMMENT 'OPEN, COMPLETED, REVIEWED, PUBLISHED, FAILED',
    expected_record_count INT NULL,
    actual_record_count INT NOT NULL DEFAULT 0,
    manifest_sha256 CHAR(64) NULL,
    error_report_json JSON NULL,
    revision INT NOT NULL DEFAULT 1,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_batch_idem (source_id, idempotency_key),
    CONSTRAINT fk_ib_source FOREIGN KEY (source_id) REFERENCES source(source_id),
    CONSTRAINT fk_ib_branch FOREIGN KEY (branch_id) REFERENCES branch(branch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS review_record (
    review_record_id VARCHAR(64) NOT NULL PRIMARY KEY,
    batch_id VARCHAR(64) NOT NULL,
    actor VARCHAR(128) NOT NULL,
    decision VARCHAR(24) NOT NULL COMMENT 'APPROVED, REJECTED',
    reason TEXT NULL,
    reviewed_payload_sha256 CHAR(64) NOT NULL,
    reviewed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_rr_batch (batch_id),
    CONSTRAINT fk_rr_batch FOREIGN KEY (batch_id) REFERENCES ingestion_batch(batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS publication_record (
    publication_id VARCHAR(64) NOT NULL PRIMARY KEY,
    menu_snapshot_id VARCHAR(64) NOT NULL,
    previous_snapshot_id VARCHAR(64) NULL,
    actor VARCHAR(128) NOT NULL,
    reason TEXT NULL,
    catalog_revision BIGINT NOT NULL,
    published_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_pr_snapshot (menu_snapshot_id),
    CONSTRAINT fk_pr_snapshot FOREIGN KEY (menu_snapshot_id) REFERENCES menu_snapshot(menu_snapshot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

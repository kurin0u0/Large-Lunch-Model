-- Flyway V4: Phase 0 Foundation Fixes + Field-Level Evidence + Variant-Level Dietary/Allergen Facets + Restaurant Profile
-- Adopted from Neon draft (docs/data-mining-enrichment-design-neon.md) as refined by Opus review (docs/data-mining-enrichment-design-opus.md).
-- MySQL 8.0 / 8.4 | utf8mb4 | FSANZ PEAL 12 allergens | Variant-level (dish_id, variant_key) facets.

-- P0-2: Migrate order-level channel fees out of dish price rows into a dedicated store x channel observation table
CREATE TABLE IF NOT EXISTS channel_fee_observation (
    fee_observation_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    source_channel VARCHAR(32) NOT NULL COMMENT 'UBER_EATS, DOORDASH, HUNGRYPANDA, GOOGLE_MAPS',
    fee_type VARCHAR(32) NOT NULL COMMENT 'DELIVERY_FEE, SERVICE_FEE, SMALL_ORDER_FEE',
    amount DECIMAL(12,2) NULL COMMENT 'NULL means unknown; never use 0.00 for unknown',
    raw_text VARCHAR(128) NULL,
    context_json JSON NULL COMMENT 'Observed area, timing, or store-level scrape context',
    observed_at DATETIME(6) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_cfo_rest_ch (restaurant_id, source_channel, fee_type, observed_at),
    CONSTRAINT fk_cfo_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- P0-3 / P0-4 / P0-5: Price condition, integer cents mirror, photo freshness honesty, placeholder flag
-- Note: prices.delivery_fee and delivery_ubereats.delivery_fee are DEPRECATED in V4; read order-level fees from channel_fee_observation.
ALTER TABLE prices
    ADD COLUMN price_condition VARCHAR(24) NOT NULL DEFAULT 'STANDARD' COMMENT 'STANDARD, MEMBER_ONLY, GUEST, PROMO',
    ADD COLUMN evidence_age VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'OBSERVED_LIVE, DATED, UNKNOWN',
    ADD COLUMN freshness_state VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'FRESH, STALE, UNKNOWN (OCR photos default UNKNOWN)',
    ADD COLUMN is_placeholder TINYINT(1) NOT NULL DEFAULT 0 COMMENT '1 if REGULAR+UNPRICED superseded by priced variants on same dish+channel',
    ADD COLUMN base_price_cents INT NULL COMMENT 'Exact AUD cents mirror of base_price for fast numeric filtering',
    ADD KEY idx_prices_condition_fresh (price_condition, freshness_state, is_placeholder),
    ADD KEY idx_prices_cents (base_price_cents);

-- P0-6: Preserve raw printed menu labels separately after splitting spice/allergen signals out of dishes.dietary_tags_json
ALTER TABLE dishes
    ADD COLUMN menu_label_raw_json JSON NULL COMMENT 'Raw printed menu labels preserved from Phase 0 split';

-- Enrichment run audit ledger
CREATE TABLE IF NOT EXISTS mining_run (
    mining_run_id VARCHAR(64) NOT NULL PRIMARY KEY,
    pipeline_version VARCHAR(32) NOT NULL,
    rules_version VARCHAR(32) NOT NULL,
    llm_model VARCHAR(64) NULL COMMENT 'NULL when Tier 3 LLM is disabled by compliance gate',
    input_snapshot_hash CHAR(64) NOT NULL,
    stats_json JSON NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Append-only field-level evidence table (source of truth for enrichment; aligns with V1 field_evidence)
CREATE TABLE IF NOT EXISTS item_attribute_evidence (
    evidence_id VARCHAR(64) NOT NULL PRIMARY KEY,
    target_type VARCHAR(16) NOT NULL COMMENT 'RESTAURANT, DISH, VARIANT',
    target_id VARCHAR(192) NOT NULL COMMENT 'restaurant_id | dish_id | dish_id:variant_key',
    canonical_ref VARCHAR(64) NULL COMMENT 'V1 canonical menu_item_id / offer_id / branch_id when available',
    attr_key VARCHAR(48) NOT NULL,
    attr_value VARCHAR(32) NOT NULL,
    evidence_type VARCHAR(24) NOT NULL COMMENT 'MENU_LABEL, NAME_KEYWORD, VARIANT_KEYWORD, DESC_KEYWORD, CUISINE_PRIOR, DETERMINISTIC_CALC, LLM_INFERRED, HUMAN',
    evidence_ref VARCHAR(255) NULL COMMENT 'Rule ID, menu_image_id, or snippet hash',
    confidence DECIMAL(4,3) NOT NULL,
    review_state VARCHAR(16) NOT NULL DEFAULT 'AUTO' COMMENT 'AUTO, HUMAN_VERIFIED, REJECTED',
    mining_run_id VARCHAR(64) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_iae_target (target_type, target_id, attr_key),
    KEY idx_iae_canonical (canonical_ref),
    KEY idx_iae_run (mining_run_id),
    CONSTRAINT fk_iae_run FOREIGN KEY (mining_run_id) REFERENCES mining_run(mining_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Variant-level wide query projection table (rebuildable deterministically from item_attribute_evidence; no JSON duplicates)
CREATE TABLE IF NOT EXISTS dish_filter_facets (
    dish_id VARCHAR(64) NOT NULL,
    variant_key VARCHAR(128) NOT NULL,
    restaurant_id VARCHAR(64) NOT NULL,
    -- 12 FSANZ PEAL allergens: CONFIRMED_PRESENT | LIKELY_PRESENT | CONFIRMED_ABSENT | UNKNOWN
    allergen_peanut VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_tree_nut VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_milk VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_egg VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_sesame VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_fish VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_crustacea VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_mollusc VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_soy VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_lupin VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_wheat VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_gluten VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    -- 6 protein presence flags: PRESENT | LIKELY_PRESENT | UNKNOWN
    protein_pork VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_beef VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_chicken VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_lamb_goat VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_seafood VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_other_poultry VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    -- 4 dietary certifications: CONFIRMED_PRESENT | OPTION_AVAILABLE | CONFIRMED_ABSENT | UNKNOWN
    cert_vegetarian VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_vegan VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_halal VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_gluten_free VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    -- 2 high-signal avoidances: PRESENT | LIKELY_PRESENT | UNKNOWN
    has_offal VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    has_alcohol VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    -- Spice, portion, popularity & conflict/verification flags
    spice_level VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'UNKNOWN, NONE, MILD, MEDIUM, HOT',
    is_spice_adjustable TINYINT(1) NOT NULL DEFAULT 0,
    portion_class VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'SINGLE, SHARED_MULTI, CATERING, UNKNOWN',
    wilson_score DECIMAL(5,4) NULL COMMENT 'Wilson lower bound (z=1.96) for Uber Eats items with rating_count > 0',
    has_conflict TINYINT(1) NOT NULL DEFAULT 0 COMMENT '1 if cross-channel or label-vs-ingredient conflict needs review',
    has_human_verified TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'STRICT allergen/cert filters require human_verified or published revision',
    mining_run_id VARCHAR(64) NOT NULL,
    PRIMARY KEY (dish_id, variant_key),
    KEY idx_dff_rest (restaurant_id),
    KEY idx_dff_common (protein_pork, spice_level, portion_class),
    KEY idx_dff_certs (cert_vegetarian, cert_vegan, cert_halal, cert_gluten_free),
    CONSTRAINT fk_dff_dish FOREIGN KEY (dish_id) REFERENCES dishes(dish_id),
    CONSTRAINT fk_dff_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_dff_run FOREIGN KEY (mining_run_id) REFERENCES mining_run(mining_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 1:1 restaurant enrichment projection table (does NOT ALTER V3 restaurants table)
CREATE TABLE IF NOT EXISTS restaurant_profile (
    restaurant_id VARCHAR(64) NOT NULL PRIMARY KEY,
    venue_type_normalized VARCHAR(32) NOT NULL DEFAULT 'restaurant' COMMENT 'restaurant, fast_food, pub_bistro, food_court',
    cuisine_group VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN' COMMENT '13 canonical cuisine groups; UNKNOWN for multi-stall food courts',
    sub_cuisine VARCHAR(32) NULL COMMENT 'Enabled ONLY for CHINESE (7 sub-cuisines); NULL for all other groups',
    serves_lunch TINYINT(1) NULL,
    serves_dinner TINYINT(1) NULL,
    open_weekends TINYINT(1) NULL,
    hours_parse_status VARCHAR(16) NOT NULL DEFAULT 'MISSING' COMMENT 'PARSED, PARTIAL, MISSING',
    typical_main_price_delivery DECIMAL(12,2) NULL COMMENT 'Median single-person standard main price (NULL if sample < 5)',
    typical_main_price_dinein DECIMAL(12,2) NULL COMMENT 'Median single-person standard main price (NULL if sample < 5)',
    price_sample_size_delivery INT NOT NULL DEFAULT 0,
    price_sample_size_dinein INT NOT NULL DEFAULT 0,
    budget_tier VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'UNDER_15, 15_TO_22, 22_TO_30, OVER_30, UNKNOWN',
    halal_venue_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'CONFIRMED_HALAL, HALAL_OPTIONS, UNKNOWN (explicit menu evidence only)',
    veg_friendly_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'VEG_ONLY, MANY_OPTIONS, SOME_OPTIONS, UNKNOWN (explicit menu evidence only)',
    mining_run_id VARCHAR(64) NOT NULL,
    KEY idx_rp_filter (cuisine_group, serves_lunch, budget_tier),
    CONSTRAINT fk_rp_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_rp_run FOREIGN KEY (mining_run_id) REFERENCES mining_run(mining_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Internal deterministic review ranking features (Sprint 1: internal ranking only, zero PII, 18-month half-life decay, zero LLM)
CREATE TABLE IF NOT EXISTS restaurant_review_features (
    restaurant_id VARCHAR(64) NOT NULL PRIMARY KEY,
    portion_signal VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'GENEROUS, NORMAL, SMALL, UNKNOWN',
    value_for_money VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'HIGH, AVERAGE, LOW, UNKNOWN',
    service_speed VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'FAST, NORMAL, SLOW_OR_QUEUE, UNKNOWN',
    solo_lunch_friendly VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'YES, MIXED, GROUP_ORIENTED, UNKNOWN',
    review_halal_mentioned TINYINT(1) NOT NULL DEFAULT 0,
    review_veg_mentioned TINYINT(1) NOT NULL DEFAULT 0,
    cash_only_mentioned TINYINT(1) NOT NULL DEFAULT 0,
    card_surcharge_mentioned TINYINT(1) NOT NULL DEFAULT 0,
    signature_dishes_json JSON NULL COMMENT 'Top matched dish_id mentions strictly verified to belong to restaurant_id',
    raw_review_count INT NOT NULL DEFAULT 0,
    weighted_sample_size DECIMAL(7,2) NOT NULL DEFAULT 0.00 COMMENT 'Sum of exponential time-decay weights (18-month half-life)',
    oldest_bucket VARCHAR(32) NULL,
    newest_bucket VARCHAR(32) NULL,
    signal_reliability VARCHAR(16) NOT NULL DEFAULT 'NONE' COMMENT 'HIGH (weighted>=6), MEDIUM (2-6), LOW (<2), NONE (0)',
    is_internal_only TINYINT(1) NOT NULL DEFAULT 1 COMMENT 'Sprint 1 guard: internal ranking only until display_allowed=ALLOWED',
    mining_run_id VARCHAR(64) NOT NULL,
    CONSTRAINT fk_rrf_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_rrf_run FOREIGN KEY (mining_run_id) REFERENCES mining_run(mining_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

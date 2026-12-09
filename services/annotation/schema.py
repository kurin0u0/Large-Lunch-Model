"""SQLite and MySQL 8.0/8.4 DDL schemas for the Large-Lunch-Model annotated database.

Table architecture explicitly fulfills:
1. Core normalized tables:
   - restaurants (餐馆表)
   - dishes (菜品表, with standardized CV/taxonomy dish_type)
   - prices (价格表, AUD DECIMAL(12,2), multi-channel & multi-variant)
2. Channel-specific tables:
   - delivery_ubereats (外卖表 — Uber Eats 来源)
   - dine_in_google_maps (堂食表 — Google Maps 来源)
3. Reference & CV provenance tables:
   - dish_type_taxonomy (菜品类型标准字典表)
   - menu_image_cv_annotations (菜单图片 CV 分类与识别台账)
"""

from __future__ import annotations

SQLITE_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dish_type_taxonomy (
    dish_type TEXT NOT NULL PRIMARY KEY,
    dish_type_zh TEXT NOT NULL,
    dish_type_en TEXT NOT NULL,
    description TEXT NULL
);

CREATE TABLE IF NOT EXISTS restaurants (
    restaurant_id TEXT NOT NULL PRIMARY KEY,          -- Matches canonical branch.branch_id (UUIDv5)
    canonical_restaurant_id TEXT NULL,                 -- Matches canonical restaurant.restaurant_id
    name_original TEXT NOT NULL,
    name_zh TEXT NULL,
    name_en TEXT NULL,
    area_id TEXT NOT NULL,                             -- sydney_kingsford | sydney_kensington
    suburb TEXT NOT NULL,                              -- Kingsford | Kensington
    state TEXT NOT NULL DEFAULT 'NSW',
    postcode TEXT NOT NULL,
    address_full TEXT NULL,
    latitude TEXT NULL,                                -- 7-decimal string
    longitude TEXT NULL,                               -- 7-decimal string
    venue_type TEXT NOT NULL DEFAULT 'restaurant',     -- restaurant | fast_food | pub_bistro
    primary_cuisine TEXT NULL,
    cuisine_tags_json TEXT NULL,                       -- JSON array of normalized cuisine tags
    phone TEXT NULL,
    website_url TEXT NULL,
    google_maps_url TEXT NULL,
    ubereats_url TEXT NULL,
    opening_hours_json TEXT NULL,                      -- Cleaned of U+202F
    price_level TEXT NULL,                             -- Cleaned of leading middle-dot
    dine_in_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    delivery_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    pickup_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    gmaps_rating TEXT NULL,                            -- DECIMAL(3,2) string
    gmaps_rating_count INTEGER NULL,
    ubereats_rating TEXT NULL,                         -- DECIMAL(3,2) string
    ubereats_delivery_fee_text TEXT NULL,
    has_ubereats_menu INTEGER NOT NULL DEFAULT 0,
    has_gmaps_menu_images INTEGER NOT NULL DEFAULT 0,
    has_gmaps_priced_menu INTEGER NOT NULL DEFAULT 0,
    has_gmaps_highlights INTEGER NOT NULL DEFAULT 0,
    ubereats_dish_count INTEGER NOT NULL DEFAULT 0,
    gmaps_dish_count INTEGER NOT NULL DEFAULT 0,
    gmaps_priced_dish_count INTEGER NOT NULL DEFAULT 0,
    menu_image_count INTEGER NOT NULL DEFAULT 0,
    menu_price_image_count INTEGER NOT NULL DEFAULT 0,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    observed_at TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS menu_image_cv_annotations (
    menu_image_id TEXT NOT NULL PRIMARY KEY,           -- Matches canonical menu_image.menu_image_id
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    area_id TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    local_rel_path TEXT NOT NULL,                      -- Relative path under data/raw/
    object_key TEXT NOT NULL,                          -- Future Cloudflare R2 key
    width_px INTEGER NULL,
    height_px INTEGER NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    image_category TEXT NOT NULL,                      -- MENU_PRICE_LIST | MENU_NO_PRICE | DISH_PHOTO | DRINK_PHOTO | STOREFRONT | OTHER
    is_menu_page INTEGER NOT NULL DEFAULT 0,
    has_prices INTEGER NOT NULL DEFAULT 0,
    detected_dish_types_json TEXT NULL,                -- JSON array of dish_type codes detected visually
    visual_summary TEXT NULL,
    extracted_dish_count INTEGER NOT NULL DEFAULT 0,
    ocr_quality TEXT NOT NULL DEFAULT 'N_A',           -- HIGH | MEDIUM | LOW | N_A
    prescan_line_count INTEGER NULL,
    prescan_price_tokens INTEGER NULL,
    cv_model TEXT NOT NULL DEFAULT 'gemini-multimodal-cv+apple-vision-ocr',
    notes TEXT NULL,
    annotated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dishes (
    dish_id TEXT NOT NULL PRIMARY KEY,                 -- Deterministic UUIDv5
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    area_id TEXT NOT NULL,
    name_original TEXT NOT NULL,
    name_zh TEXT NULL,
    name_en TEXT NULL,
    normalized_name_key TEXT NOT NULL,
    dish_type TEXT NOT NULL REFERENCES dish_type_taxonomy(dish_type),
    dish_type_zh TEXT NOT NULL,
    original_category TEXT NULL,
    description TEXT NULL,
    dietary_tags_json TEXT NULL,                       -- Only explicitly evidenced tags; NULL if none
    source_channels TEXT NOT NULL,                     -- UBER_EATS | GOOGLE_MAPS | BOTH
    cv_annotated INTEGER NOT NULL DEFAULT 0,           -- 1 if extracted/recognized via CV from menu/dish image
    extraction_method TEXT NOT NULL,                   -- PLAYWRIGHT_DOM | CV_VLM_OCR | CV_DISH_VISION | GMAPS_HIGHLIGHT | MERGED
    canonical_menu_item_id TEXT NULL,
    source_menu_image_id TEXT NULL REFERENCES menu_image_cv_annotations(menu_image_id),
    image_url TEXT NULL,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prices (
    price_id TEXT NOT NULL PRIMARY KEY,                -- Deterministic UUIDv5
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    dish_id TEXT NOT NULL REFERENCES dishes(dish_id),
    source_channel TEXT NOT NULL,                      -- UBER_EATS | GOOGLE_MAPS
    fulfillment_type TEXT NOT NULL,                    -- DELIVERY | DINE_IN
    variant_key TEXT NOT NULL DEFAULT 'REGULAR',
    variant_label TEXT NULL,
    base_price TEXT NULL,                              -- Exact 2-decimal AUD string; NULL = unknown (never 0.00 for unknown)
    price_raw_text TEXT NULL,
    currency TEXT NOT NULL DEFAULT 'AUD',
    tax_status TEXT NOT NULL DEFAULT 'INCLUSIVE',      -- INCLUSIVE | EXCLUSIVE | UNKNOWN
    budget_scope TEXT NOT NULL DEFAULT 'MENU_SUBTOTAL',
    delivery_fee TEXT NULL,                            -- Exact 2-decimal AUD string or NULL
    price_status TEXT NOT NULL,                        -- VALID | ZERO_REQUIRES_OPTIONS | UNPRICED | OBSCURED_IN_IMAGE
    extraction_method TEXT NOT NULL,                   -- PLAYWRIGHT_DOM | CV_VLM_OCR | CV_DISH_VISION | GMAPS_HIGHLIGHT
    evidence_type TEXT NOT NULL DEFAULT 'OBSERVED',    -- OBSERVED | INFERRED
    confidence TEXT NOT NULL DEFAULT '1.000',
    source_menu_image_id TEXT NULL REFERENCES menu_image_cv_annotations(menu_image_id),
    canonical_offer_id TEXT NULL,
    canonical_offer_version_id TEXT NULL,
    observed_at TEXT NULL,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    created_at TEXT NOT NULL
);

-- 外卖表（Uber Eats 来源）
CREATE TABLE IF NOT EXISTS delivery_ubereats (
    id TEXT NOT NULL PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    dish_id TEXT NOT NULL REFERENCES dishes(dish_id),
    price_id TEXT NOT NULL REFERENCES prices(price_id),
    area_id TEXT NOT NULL,
    suburb TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    dish_name_original TEXT NOT NULL,
    dish_name_zh TEXT NULL,
    dish_name_en TEXT NULL,
    dish_type TEXT NOT NULL REFERENCES dish_type_taxonomy(dish_type),
    dish_type_zh TEXT NOT NULL,
    original_category TEXT NULL,
    description TEXT NULL,
    variant_key TEXT NOT NULL DEFAULT 'REGULAR',
    variant_label TEXT NULL,
    base_price TEXT NULL,
    currency TEXT NOT NULL DEFAULT 'AUD',
    delivery_fee TEXT NULL,
    price_status TEXT NOT NULL,
    thumbs_up_pct TEXT NULL,
    rating_count INTEGER NULL,
    popularity_badge TEXT NULL,
    image_url TEXT NULL,
    external_item_id TEXT NULL,
    ubereats_store_url TEXT NULL,
    observed_at TEXT NULL,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT'
);

-- 堂食表（Google Maps 来源：含菜单原图 CV/OCR 提取 + Google Maps Highlights + 菜品实拍 CV 辨析）
CREATE TABLE IF NOT EXISTS dine_in_google_maps (
    id TEXT NOT NULL PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    dish_id TEXT NOT NULL REFERENCES dishes(dish_id),
    price_id TEXT NOT NULL REFERENCES prices(price_id),
    area_id TEXT NOT NULL,
    suburb TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    dish_name_original TEXT NOT NULL,
    dish_name_zh TEXT NULL,
    dish_name_en TEXT NULL,
    dish_type TEXT NOT NULL REFERENCES dish_type_taxonomy(dish_type),
    dish_type_zh TEXT NOT NULL,
    original_category TEXT NULL,
    description TEXT NULL,
    variant_key TEXT NOT NULL DEFAULT 'REGULAR',
    variant_label TEXT NULL,
    base_price TEXT NULL,
    price_raw_text TEXT NULL,
    currency TEXT NOT NULL DEFAULT 'AUD',
    price_status TEXT NOT NULL,
    record_origin TEXT NOT NULL,                       -- MENU_IMAGE_OCR | GMAPS_HIGHLIGHT | DISH_PHOTO_CV
    source_menu_image_id TEXT NULL REFERENCES menu_image_cv_annotations(menu_image_id),
    source_image_rel_path TEXT NULL,
    popularity_badge TEXT NULL,
    image_url TEXT NULL,
    extraction_method TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT '1.000',
    observed_at TEXT NULL,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT'
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_restaurants_area ON restaurants(area_id, suburb);
CREATE INDEX IF NOT EXISTS idx_restaurants_cuisine ON restaurants(primary_cuisine);
CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON dishes(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dishes_type ON dishes(dish_type);
CREATE INDEX IF NOT EXISTS idx_dishes_area ON dishes(area_id, dish_type);
CREATE INDEX IF NOT EXISTS idx_prices_restaurant_channel ON prices(restaurant_id, source_channel, fulfillment_type);
CREATE INDEX IF NOT EXISTS idx_prices_dish ON prices(dish_id);
CREATE INDEX IF NOT EXISTS idx_prices_status ON prices(price_status, base_price);
CREATE INDEX IF NOT EXISTS idx_delivery_ue_rest ON delivery_ubereats(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_delivery_ue_area_type ON delivery_ubereats(area_id, dish_type);
CREATE INDEX IF NOT EXISTS idx_dinein_gm_rest ON dine_in_google_maps(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dinein_gm_area_type ON dine_in_google_maps(area_id, dish_type);
CREATE INDEX IF NOT EXISTS idx_dinein_gm_origin ON dine_in_google_maps(record_origin, price_status);
CREATE INDEX IF NOT EXISTS idx_img_cv_rest ON menu_image_cv_annotations(restaurant_id, image_category);

-- Helpful analytical views
CREATE VIEW IF NOT EXISTS v_area_summary AS
SELECT
    r.area_id,
    r.suburb,
    COUNT(DISTINCT r.restaurant_id) AS restaurant_count,
    SUM(r.has_ubereats_menu) AS ubereats_restaurant_count,
    SUM(r.has_gmaps_menu_images) AS gmaps_image_restaurant_count,
    SUM(r.has_gmaps_priced_menu) AS gmaps_priced_restaurant_count,
    SUM(r.ubereats_dish_count) AS ubereats_delivery_rows,
    SUM(r.gmaps_dish_count) AS gmaps_dine_in_rows,
    SUM(r.gmaps_priced_dish_count) AS gmaps_dine_in_priced_rows
FROM restaurants r
GROUP BY r.area_id, r.suburb;

CREATE VIEW IF NOT EXISTS v_dish_type_distribution AS
SELECT
    t.dish_type,
    t.dish_type_zh,
    COUNT(DISTINCT d.dish_id) AS total_unique_dishes,
    (SELECT COUNT(*) FROM delivery_ubereats u WHERE u.dish_type = t.dish_type) AS ubereats_delivery_count,
    (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.dish_type = t.dish_type) AS gmaps_dine_in_count,
    (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.dish_type = t.dish_type AND g.price_status = 'VALID') AS gmaps_dine_in_priced_count
FROM dish_type_taxonomy t
LEFT JOIN dishes d ON d.dish_type = t.dish_type
GROUP BY t.dish_type, t.dish_type_zh
ORDER BY total_unique_dishes DESC;

CREATE VIEW IF NOT EXISTS v_price_comparison_dinein_vs_delivery AS
SELECT
    r.area_id,
    r.name_original AS restaurant_name,
    d.dish_id,
    d.name_original AS dish_name,
    d.dish_type,
    d.dish_type_zh,
    MIN(CASE WHEN p.source_channel = 'GOOGLE_MAPS' AND p.price_status = 'VALID' THEN CAST(p.base_price AS REAL) END) AS dine_in_min_aud,
    MIN(CASE WHEN p.source_channel = 'UBER_EATS' AND p.price_status = 'VALID' THEN CAST(p.base_price AS REAL) END) AS ubereats_min_aud,
    ROUND(
        MIN(CASE WHEN p.source_channel = 'UBER_EATS' AND p.price_status = 'VALID' THEN CAST(p.base_price AS REAL) END) -
        MIN(CASE WHEN p.source_channel = 'GOOGLE_MAPS' AND p.price_status = 'VALID' THEN CAST(p.base_price AS REAL) END),
        2
    ) AS delivery_markup_aud
FROM dishes d
JOIN restaurants r ON r.restaurant_id = d.restaurant_id
JOIN prices p ON p.dish_id = d.dish_id
WHERE d.source_channels = 'BOTH'
GROUP BY r.area_id, r.name_original, d.dish_id, d.name_original, d.dish_type, d.dish_type_zh
HAVING dine_in_min_aud IS NOT NULL AND ubereats_min_aud IS NOT NULL;
"""


MYSQL_DDL = """-- Large-Lunch-Model Annotated Database Schema (MySQL 8.0 / 8.4)
-- Charset: utf8mb4 / utf8mb4_0900_ai_ci | Currency: AUD DECIMAL(12,2) | Budget Scope: MENU_SUBTOTAL

CREATE DATABASE IF NOT EXISTS large_lunch_annotated
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;
USE large_lunch_annotated;

SET FOREIGN_KEY_CHECKS = 0;

CREATE TABLE IF NOT EXISTS dish_type_taxonomy (
    dish_type VARCHAR(64) NOT NULL PRIMARY KEY,
    dish_type_zh VARCHAR(64) NOT NULL,
    dish_type_en VARCHAR(128) NOT NULL,
    description TEXT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS restaurants (
    restaurant_id VARCHAR(64) NOT NULL PRIMARY KEY,
    canonical_restaurant_id VARCHAR(64) NULL,
    name_original VARCHAR(255) NOT NULL,
    name_zh VARCHAR(255) NULL,
    name_en VARCHAR(255) NULL,
    area_id VARCHAR(64) NOT NULL,
    suburb VARCHAR(128) NOT NULL,
    state VARCHAR(32) NOT NULL DEFAULT 'NSW',
    postcode VARCHAR(16) NOT NULL,
    address_full VARCHAR(512) NULL,
    latitude DECIMAL(10,7) NULL,
    longitude DECIMAL(10,7) NULL,
    venue_type VARCHAR(64) NOT NULL DEFAULT 'restaurant',
    primary_cuisine VARCHAR(64) NULL,
    cuisine_tags_json JSON NULL,
    phone VARCHAR(64) NULL,
    website_url VARCHAR(1024) NULL,
    google_maps_url VARCHAR(1024) NULL,
    ubereats_url VARCHAR(1024) NULL,
    opening_hours_json JSON NULL,
    price_level VARCHAR(32) NULL,
    dine_in_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    delivery_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    pickup_status VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    gmaps_rating DECIMAL(3,2) NULL,
    gmaps_rating_count INT NULL,
    ubereats_rating DECIMAL(3,2) NULL,
    ubereats_delivery_fee_text VARCHAR(64) NULL,
    has_ubereats_menu TINYINT(1) NOT NULL DEFAULT 0,
    has_gmaps_menu_images TINYINT(1) NOT NULL DEFAULT 0,
    has_gmaps_priced_menu TINYINT(1) NOT NULL DEFAULT 0,
    has_gmaps_highlights TINYINT(1) NOT NULL DEFAULT 0,
    ubereats_dish_count INT NOT NULL DEFAULT 0,
    gmaps_dish_count INT NOT NULL DEFAULT 0,
    gmaps_priced_dish_count INT NOT NULL DEFAULT 0,
    menu_image_count INT NOT NULL DEFAULT 0,
    menu_price_image_count INT NOT NULL DEFAULT 0,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    observed_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    KEY idx_restaurants_area (area_id, suburb),
    KEY idx_restaurants_cuisine (primary_cuisine)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS menu_image_cv_annotations (
    menu_image_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    area_id VARCHAR(64) NOT NULL,
    restaurant_name VARCHAR(255) NOT NULL,
    local_rel_path VARCHAR(512) NOT NULL,
    object_key VARCHAR(512) NOT NULL,
    width_px INT NULL,
    height_px INT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    image_category VARCHAR(32) NOT NULL,
    is_menu_page TINYINT(1) NOT NULL DEFAULT 0,
    has_prices TINYINT(1) NOT NULL DEFAULT 0,
    detected_dish_types_json JSON NULL,
    visual_summary TEXT NULL,
    extracted_dish_count INT NOT NULL DEFAULT 0,
    ocr_quality VARCHAR(16) NOT NULL DEFAULT 'N_A',
    prescan_line_count INT NULL,
    prescan_price_tokens INT NULL,
    cv_model VARCHAR(128) NOT NULL DEFAULT 'gemini-multimodal-cv+apple-vision-ocr',
    notes TEXT NULL,
    annotated_at DATETIME(6) NOT NULL,
    KEY idx_img_cv_rest (restaurant_id, image_category),
    CONSTRAINT fk_img_cv_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dishes (
    dish_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    area_id VARCHAR(64) NOT NULL,
    name_original VARCHAR(512) NOT NULL,
    name_zh VARCHAR(512) NULL,
    name_en VARCHAR(512) NULL,
    normalized_name_key VARCHAR(512) NOT NULL,
    dish_type VARCHAR(64) NOT NULL,
    dish_type_zh VARCHAR(64) NOT NULL,
    original_category VARCHAR(255) NULL,
    description TEXT NULL,
    dietary_tags_json JSON NULL,
    source_channels VARCHAR(32) NOT NULL,
    cv_annotated TINYINT(1) NOT NULL DEFAULT 0,
    extraction_method VARCHAR(64) NOT NULL,
    canonical_menu_item_id VARCHAR(64) NULL,
    source_menu_image_id VARCHAR(64) NULL,
    image_url VARCHAR(2048) NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    KEY idx_dishes_restaurant (restaurant_id),
    KEY idx_dishes_type (dish_type),
    KEY idx_dishes_area (area_id, dish_type),
    CONSTRAINT fk_dishes_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_dishes_type FOREIGN KEY (dish_type) REFERENCES dish_type_taxonomy(dish_type),
    CONSTRAINT fk_dishes_img FOREIGN KEY (source_menu_image_id) REFERENCES menu_image_cv_annotations(menu_image_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS prices (
    price_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NOT NULL,
    source_channel VARCHAR(32) NOT NULL,
    fulfillment_type VARCHAR(16) NOT NULL,
    variant_key VARCHAR(128) NOT NULL DEFAULT 'REGULAR',
    variant_label VARCHAR(255) NULL,
    base_price DECIMAL(12,2) NULL,
    price_raw_text VARCHAR(255) NULL,
    currency CHAR(3) NOT NULL DEFAULT 'AUD',
    tax_status VARCHAR(16) NOT NULL DEFAULT 'INCLUSIVE',
    budget_scope VARCHAR(32) NOT NULL DEFAULT 'MENU_SUBTOTAL',
    delivery_fee DECIMAL(12,2) NULL,
    price_status VARCHAR(32) NOT NULL,
    extraction_method VARCHAR(64) NOT NULL,
    evidence_type VARCHAR(24) NOT NULL DEFAULT 'OBSERVED',
    confidence DECIMAL(4,3) NOT NULL DEFAULT 1.000,
    source_menu_image_id VARCHAR(64) NULL,
    canonical_offer_id VARCHAR(64) NULL,
    canonical_offer_version_id VARCHAR(64) NULL,
    observed_at DATETIME(6) NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    created_at DATETIME(6) NOT NULL,
    KEY idx_prices_rest_ch (restaurant_id, source_channel, fulfillment_type),
    KEY idx_prices_dish (dish_id),
    KEY idx_prices_status (price_status, base_price),
    CONSTRAINT chk_prices_nonneg CHECK (base_price IS NULL OR base_price >= 0.00),
    CONSTRAINT fk_prices_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_prices_dish FOREIGN KEY (dish_id) REFERENCES dishes(dish_id),
    CONSTRAINT fk_prices_img FOREIGN KEY (source_menu_image_id) REFERENCES menu_image_cv_annotations(menu_image_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS delivery_ubereats (
    id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NOT NULL,
    price_id VARCHAR(64) NOT NULL,
    area_id VARCHAR(64) NOT NULL,
    suburb VARCHAR(128) NOT NULL,
    restaurant_name VARCHAR(255) NOT NULL,
    dish_name_original VARCHAR(512) NOT NULL,
    dish_name_zh VARCHAR(512) NULL,
    dish_name_en VARCHAR(512) NULL,
    dish_type VARCHAR(64) NOT NULL,
    dish_type_zh VARCHAR(64) NOT NULL,
    original_category VARCHAR(255) NULL,
    description TEXT NULL,
    variant_key VARCHAR(128) NOT NULL DEFAULT 'REGULAR',
    variant_label VARCHAR(255) NULL,
    base_price DECIMAL(12,2) NULL,
    currency CHAR(3) NOT NULL DEFAULT 'AUD',
    delivery_fee DECIMAL(12,2) NULL,
    price_status VARCHAR(32) NOT NULL,
    thumbs_up_pct DECIMAL(5,2) NULL,
    rating_count INT NULL,
    popularity_badge VARCHAR(128) NULL,
    image_url VARCHAR(2048) NULL,
    external_item_id VARCHAR(255) NULL,
    ubereats_store_url VARCHAR(1024) NULL,
    observed_at DATETIME(6) NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    KEY idx_delivery_ue_rest (restaurant_id),
    KEY idx_delivery_ue_area_type (area_id, dish_type),
    CONSTRAINT fk_due_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_due_dish FOREIGN KEY (dish_id) REFERENCES dishes(dish_id),
    CONSTRAINT fk_due_price FOREIGN KEY (price_id) REFERENCES prices(price_id),
    CONSTRAINT fk_due_type FOREIGN KEY (dish_type) REFERENCES dish_type_taxonomy(dish_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dine_in_google_maps (
    id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) NOT NULL,
    price_id VARCHAR(64) NOT NULL,
    area_id VARCHAR(64) NOT NULL,
    suburb VARCHAR(128) NOT NULL,
    restaurant_name VARCHAR(255) NOT NULL,
    dish_name_original VARCHAR(512) NOT NULL,
    dish_name_zh VARCHAR(512) NULL,
    dish_name_en VARCHAR(512) NULL,
    dish_type VARCHAR(64) NOT NULL,
    dish_type_zh VARCHAR(64) NOT NULL,
    original_category VARCHAR(255) NULL,
    description TEXT NULL,
    variant_key VARCHAR(128) NOT NULL DEFAULT 'REGULAR',
    variant_label VARCHAR(255) NULL,
    base_price DECIMAL(12,2) NULL,
    price_raw_text VARCHAR(255) NULL,
    currency CHAR(3) NOT NULL DEFAULT 'AUD',
    price_status VARCHAR(32) NOT NULL,
    record_origin VARCHAR(32) NOT NULL,
    source_menu_image_id VARCHAR(64) NULL,
    source_image_rel_path VARCHAR(512) NULL,
    popularity_badge VARCHAR(128) NULL,
    image_url VARCHAR(2048) NULL,
    extraction_method VARCHAR(64) NOT NULL,
    evidence_type VARCHAR(24) NOT NULL,
    confidence DECIMAL(4,3) NOT NULL DEFAULT 1.000,
    observed_at DATETIME(6) NULL,
    workflow_state VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    KEY idx_dinein_gm_rest (restaurant_id),
    KEY idx_dinein_gm_area_type (area_id, dish_type),
    KEY idx_dinein_gm_origin (record_origin, price_status),
    CONSTRAINT fk_dgm_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id),
    CONSTRAINT fk_dgm_dish FOREIGN KEY (dish_id) REFERENCES dishes(dish_id),
    CONSTRAINT fk_dgm_price FOREIGN KEY (price_id) REFERENCES prices(price_id),
    CONSTRAINT fk_dgm_type FOREIGN KEY (dish_type) REFERENCES dish_type_taxonomy(dish_type),
    CONSTRAINT fk_dgm_img FOREIGN KEY (source_menu_image_id) REFERENCES menu_image_cv_annotations(menu_image_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

SET FOREIGN_KEY_CHECKS = 1;
"""

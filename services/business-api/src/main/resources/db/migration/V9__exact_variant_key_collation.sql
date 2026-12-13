-- Enforce exact (case- and accent-sensitive) matching for catalog variant/attribute keys
-- and price_condition enum values, eliminating utf8mb4_0900_ai_ci cross-variant collisions
-- in facet_verification lookups and matching SQLite binary comparison semantics.

ALTER TABLE catalog_offer
    MODIFY COLUMN dish_id VARCHAR(64) COLLATE utf8mb4_0900_bin NOT NULL,
    MODIFY COLUMN variant_key VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL;

ALTER TABLE facet_verification
    MODIFY COLUMN dish_id VARCHAR(64) COLLATE utf8mb4_0900_bin NOT NULL,
    MODIFY COLUMN variant_key VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL,
    MODIFY COLUMN attr_key VARCHAR(48) COLLATE utf8mb4_0900_bin NOT NULL;

ALTER TABLE prices
    MODIFY COLUMN price_condition VARCHAR(32) COLLATE utf8mb4_0900_bin NOT NULL DEFAULT 'UNKNOWN';

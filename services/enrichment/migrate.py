"""Checksum-verified transactional SQLite migration runner (P0-7) and V4 DDL definitions.

Separate SQLite DDL from MySQL 8.4 Flyway DDL (per Opus §2.7 / §5) so neither dialect
uses incompatible syntax, while preserving 1:1 logical schema parity.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3

MIGRATION_V4_VERSION = "V4__add_enrichment_evidence_and_facets"

SQLITE_V4_TABLES_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT NOT NULL PRIMARY KEY,
    checksum_sha256 TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS channel_fee_observation (
    fee_observation_id TEXT NOT NULL PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    source_channel TEXT NOT NULL,
    fee_type TEXT NOT NULL,
    amount TEXT NULL,
    raw_text TEXT NULL,
    context_json TEXT NULL,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mining_run (
    mining_run_id TEXT NOT NULL PRIMARY KEY,
    pipeline_version TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    llm_model TEXT NULL,
    input_snapshot_hash TEXT NOT NULL,
    stats_json TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS item_attribute_evidence (
    evidence_id TEXT NOT NULL PRIMARY KEY,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    canonical_ref TEXT NULL,
    attr_key TEXT NOT NULL,
    attr_value TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    evidence_ref TEXT NULL,
    confidence TEXT NOT NULL,
    review_state TEXT NOT NULL DEFAULT 'AUTO',
    mining_run_id TEXT NOT NULL REFERENCES mining_run(mining_run_id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dish_filter_facets (
    dish_id TEXT NOT NULL REFERENCES dishes(dish_id),
    variant_key TEXT NOT NULL,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(restaurant_id),
    allergen_peanut TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_tree_nut TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_milk TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_egg TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_sesame TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_fish TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_crustacea TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_mollusc TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_soy TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_lupin TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_wheat TEXT NOT NULL DEFAULT 'UNKNOWN',
    allergen_gluten TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_pork TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_beef TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_chicken TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_lamb_goat TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_seafood TEXT NOT NULL DEFAULT 'UNKNOWN',
    protein_other_poultry TEXT NOT NULL DEFAULT 'UNKNOWN',
    cert_vegetarian TEXT NOT NULL DEFAULT 'UNKNOWN',
    cert_vegan TEXT NOT NULL DEFAULT 'UNKNOWN',
    cert_halal TEXT NOT NULL DEFAULT 'UNKNOWN',
    cert_gluten_free TEXT NOT NULL DEFAULT 'UNKNOWN',
    has_offal TEXT NOT NULL DEFAULT 'UNKNOWN',
    has_alcohol TEXT NOT NULL DEFAULT 'UNKNOWN',
    spice_level TEXT NOT NULL DEFAULT 'UNKNOWN',
    is_spice_adjustable INTEGER NOT NULL DEFAULT 0,
    portion_class TEXT NOT NULL DEFAULT 'UNKNOWN',
    wilson_score TEXT NULL,
    has_conflict INTEGER NOT NULL DEFAULT 0,
    has_human_verified INTEGER NOT NULL DEFAULT 0,
    mining_run_id TEXT NOT NULL REFERENCES mining_run(mining_run_id),
    PRIMARY KEY (dish_id, variant_key)
);

CREATE TABLE IF NOT EXISTS restaurant_profile (
    restaurant_id TEXT NOT NULL PRIMARY KEY REFERENCES restaurants(restaurant_id),
    venue_type_normalized TEXT NOT NULL DEFAULT 'restaurant',
    cuisine_group TEXT NOT NULL DEFAULT 'UNKNOWN',
    sub_cuisine TEXT NULL,
    serves_lunch INTEGER NULL,
    serves_dinner INTEGER NULL,
    open_weekends INTEGER NULL,
    hours_parse_status TEXT NOT NULL DEFAULT 'MISSING',
    typical_main_price_delivery TEXT NULL,
    typical_main_price_dinein TEXT NULL,
    price_sample_size_delivery INTEGER NOT NULL DEFAULT 0,
    price_sample_size_dinein INTEGER NOT NULL DEFAULT 0,
    budget_tier TEXT NOT NULL DEFAULT 'UNKNOWN',
    halal_venue_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    veg_friendly_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    mining_run_id TEXT NOT NULL REFERENCES mining_run(mining_run_id)
);

CREATE TABLE IF NOT EXISTS restaurant_review_features (
    restaurant_id TEXT NOT NULL PRIMARY KEY REFERENCES restaurants(restaurant_id),
    portion_signal TEXT NOT NULL DEFAULT 'UNKNOWN',
    value_for_money TEXT NOT NULL DEFAULT 'UNKNOWN',
    service_speed TEXT NOT NULL DEFAULT 'UNKNOWN',
    solo_lunch_friendly TEXT NOT NULL DEFAULT 'UNKNOWN',
    review_halal_mentioned INTEGER NOT NULL DEFAULT 0,
    review_veg_mentioned INTEGER NOT NULL DEFAULT 0,
    cash_only_mentioned INTEGER NOT NULL DEFAULT 0,
    card_surcharge_mentioned INTEGER NOT NULL DEFAULT 0,
    signature_dishes_json TEXT NULL,
    raw_review_count INTEGER NOT NULL DEFAULT 0,
    weighted_sample_size TEXT NOT NULL DEFAULT '0.00',
    oldest_bucket TEXT NULL,
    newest_bucket TEXT NULL,
    signal_reliability TEXT NOT NULL DEFAULT 'NONE',
    is_internal_only INTEGER NOT NULL DEFAULT 1,
    mining_run_id TEXT NOT NULL REFERENCES mining_run(mining_run_id)
);

CREATE INDEX IF NOT EXISTS idx_cfo_rest_ch ON channel_fee_observation(restaurant_id, source_channel, fee_type, observed_at);
CREATE INDEX IF NOT EXISTS idx_iae_target ON item_attribute_evidence(target_type, target_id, attr_key);
CREATE INDEX IF NOT EXISTS idx_iae_canonical ON item_attribute_evidence(canonical_ref);
CREATE INDEX IF NOT EXISTS idx_iae_run ON item_attribute_evidence(mining_run_id);
CREATE INDEX IF NOT EXISTS idx_dff_rest ON dish_filter_facets(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dff_common ON dish_filter_facets(protein_pork, spice_level, portion_class);
CREATE INDEX IF NOT EXISTS idx_dff_certs ON dish_filter_facets(cert_vegetarian, cert_vegan, cert_halal, cert_gluten_free);
CREATE INDEX IF NOT EXISTS idx_rp_filter ON restaurant_profile(cuisine_group, serves_lunch, budget_tier);
"""

SQLITE_ALTER_COLUMNS: list[tuple[str, str, str]] = [
    ("prices", "price_condition", "TEXT NOT NULL DEFAULT 'STANDARD'"),
    ("prices", "evidence_age", "TEXT NOT NULL DEFAULT 'UNKNOWN'"),
    ("prices", "freshness_state", "TEXT NOT NULL DEFAULT 'UNKNOWN'"),
    ("prices", "is_placeholder", "INTEGER NOT NULL DEFAULT 0"),
    ("prices", "base_price_cents", "INTEGER NULL"),
    ("dishes", "menu_label_raw_json", "TEXT NULL"),
]


def _compute_checksum() -> str:
    payload = SQLITE_V4_TABLES_DDL + "\n" + repr(SQLITE_ALTER_COLUMNS)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_sqlite_v4_migration(conn: sqlite3.Connection) -> dict[str, str]:
    """Apply V4 schema migration transactionally with checksum verification (P0-7)."""
    checksum = _compute_checksum()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT NOT NULL PRIMARY KEY,
            checksum_sha256 TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )

    existing = conn.execute(
        "SELECT checksum_sha256, applied_at FROM schema_migrations WHERE version = ?",
        (MIGRATION_V4_VERSION,),
    ).fetchone()
    if existing:
        if existing[0] != checksum:
            raise RuntimeError(
                f"Migration checksum mismatch for {MIGRATION_V4_VERSION}: "
                f"db={existing[0]} != code={checksum}"
            )
        return {"status": "ALREADY_APPLIED", "version": MIGRATION_V4_VERSION, "checksum": checksum}

    with conn:
        for tbl, col, col_def in SQLITE_ALTER_COLUMNS:
            existing_cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()}
            if col not in existing_cols:
                conn.execute(f'ALTER TABLE "{tbl}" ADD COLUMN "{col}" {col_def}')

        # Execute each CREATE TABLE / CREATE INDEX statement cleanly within the transaction
        for stmt in SQLITE_V4_TABLES_DDL.split(";"):
            s = stmt.strip()
            if not s or s.upper().startswith("PRAGMA"):
                continue
            conn.execute(s)

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_prices_condition_fresh ON prices(price_condition, freshness_state, is_placeholder)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_prices_cents ON prices(base_price_cents)"
        )

        # Helpful V4 analytical views
        conn.execute("DROP VIEW IF EXISTS v_strict_budget_candidates")
        conn.execute(
            """
            CREATE VIEW v_strict_budget_candidates AS
            SELECT
                p.price_id,
                p.restaurant_id,
                r.area_id,
                r.name_original AS restaurant_name,
                rp.cuisine_group,
                rp.sub_cuisine,
                rp.serves_lunch,
                rp.budget_tier,
                p.dish_id,
                d.name_original AS dish_name,
                d.dish_type,
                d.dish_type_zh,
                p.source_channel,
                p.fulfillment_type,
                p.variant_key,
                p.variant_label,
                p.base_price,
                p.base_price_cents,
                p.price_condition,
                p.freshness_state,
                dff.spice_level,
                dff.portion_class,
                dff.protein_pork,
                dff.protein_beef,
                dff.protein_chicken,
                dff.protein_seafood,
                dff.cert_vegetarian,
                dff.cert_vegan,
                dff.cert_halal,
                dff.cert_gluten_free,
                dff.allergen_peanut,
                dff.allergen_tree_nut,
                dff.allergen_milk,
                dff.allergen_egg,
                dff.allergen_gluten,
                dff.wilson_score,
                dff.has_human_verified
            FROM prices p
            JOIN restaurants r ON r.restaurant_id = p.restaurant_id
            JOIN dishes d ON d.dish_id = p.dish_id
            LEFT JOIN restaurant_profile rp ON rp.restaurant_id = p.restaurant_id
            LEFT JOIN dish_filter_facets dff
              ON dff.dish_id = p.dish_id AND dff.variant_key = p.variant_key
            WHERE p.price_status = 'VALID'
              AND p.price_condition = 'STANDARD'
              AND p.is_placeholder = 0
              AND p.base_price_cents IS NOT NULL
              AND p.base_price_cents > 0
            """
        )

        conn.execute(
            "INSERT INTO schema_migrations (version, checksum_sha256, applied_at) VALUES (?, ?, ?)",
            (MIGRATION_V4_VERSION, checksum, now_iso),
        )

    return {"status": "APPLIED", "version": MIGRATION_V4_VERSION, "checksum": checksum}


def load_mysql_v4_ddl(repo_root: Path) -> str:
    v4_path = (
        repo_root
        / "services"
        / "business-api"
        / "src"
        / "main"
        / "resources"
        / "db"
        / "migration"
        / "V4__add_enrichment_evidence_and_facets.sql"
    )
    return v4_path.read_text(encoding="utf-8")

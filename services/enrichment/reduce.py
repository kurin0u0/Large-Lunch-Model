"""Pure deterministic reducer: guarded JSONL evidence -> dish_filter_facets, restaurant_profile,
restaurant_review_features, item_attribute_evidence, and multi-format exports (SQLite + MySQL + CSV).

Conflict resolution principle (Asymmetric Safety):
- HUMAN_VERIFIED always takes precedence when present.
- For allergens: CONFIRMED_PRESENT > LIKELY_PRESENT > CONFIRMED_ABSENT (safer side wins on conflict!) > UNKNOWN.
- For dietary certs: CONFIRMED_ABSENT > CONFIRMED_PRESENT > OPTION_AVAILABLE > UNKNOWN (safer side wins!).
- For proteins & avoidances: PRESENT > LIKELY_PRESENT > UNKNOWN.
- For spice: HOT > MEDIUM > MILD > NONE > UNKNOWN.
- For portion: CATERING > SHARED_MULTI > SINGLE > UNKNOWN.
"""

from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import uuid

from services.annotation.schema import MYSQL_DDL as V3_MYSQL_DDL
from .migrate import SQLITE_V4_TABLES_DDL, apply_sqlite_v4_migration, apply_sqlite_v5_migration, load_mysql_v4_ddl
from .tier1 import compute_restaurant_price_profiles, parse_opening_hours_profile, resolve_restaurant_cuisine
from .tier2 import CERT_KEYS, PEAL_ALLERGENS, PROTEIN_KEYS

REDUCE_UUID_NS = uuid.UUID("7f31e2a9-4c8d-41d5-a0e6-29b8d47c13ef")

ALLERGEN_PRECEDENCE = {"UNKNOWN": 0, "CONFIRMED_ABSENT": 1, "LIKELY_PRESENT": 2, "CONFIRMED_PRESENT": 3}
CERT_PRECEDENCE = {"UNKNOWN": 0, "OPTION_AVAILABLE": 1, "CONFIRMED_PRESENT": 2, "CONFIRMED_ABSENT": 3}
PRESENCE_PRECEDENCE = {"UNKNOWN": 0, "LIKELY_PRESENT": 1, "PRESENT": 2}
SPICE_PRECEDENCE = {"UNKNOWN": 0, "NONE": 1, "MILD": 2, "MEDIUM": 3, "HOT": 4}
PORTION_PRECEDENCE = {"UNKNOWN": 0, "SINGLE": 1, "SHARED_MULTI": 2, "CATERING": 3}


def stable_ev_id(*parts: str) -> str:
    return str(uuid.uuid5(REDUCE_UUID_NS, "|".join(parts)))


def _resolve_attr(attr_key: str, records: list[dict]) -> str:
    if not records:
        return "UNKNOWN"
    # Human verified records override AUTO records
    human = [r for r in records if r.get("review_state") == "HUMAN_VERIFIED"]
    pool = human if human else records

    if attr_key in PEAL_ALLERGENS:
        # Special case: if explicit MENU_LABEL says gluten-free / dairy-free AND the only positive hits
        # are weak CUISINE_PRIOR or DESC_KEYWORD, MENU_LABEL CONFIRMED_ABSENT beats LIKELY_PRESENT,
        # while CONFIRMED_PRESENT from NAME/VARIANT still wins safely and triggers conflict!
        has_confirmed_present = any(r["attr_value"] == "CONFIRMED_PRESENT" for r in pool)
        has_menu_absent = any(
            r["attr_value"] == "CONFIRMED_ABSENT" and r["evidence_type"] in ("MENU_LABEL", "HUMAN") for r in pool
        )
        if has_confirmed_present:
            return "CONFIRMED_PRESENT"
        if has_menu_absent:
            return "CONFIRMED_ABSENT"
        return max((r["attr_value"] for r in pool), key=lambda v: ALLERGEN_PRECEDENCE.get(v, 0))

    if attr_key in CERT_KEYS:
        return max((r["attr_value"] for r in pool), key=lambda v: CERT_PRECEDENCE.get(v, 0))

    if attr_key in PROTEIN_KEYS or attr_key in ("has_offal", "has_alcohol"):
        return max((r["attr_value"] for r in pool), key=lambda v: PRESENCE_PRECEDENCE.get(v, 0))

    if attr_key == "spice_level":
        # Explicit NONE from dish name ("Non-spicy Noodle") overrides generic MEDIUM/MILD unless HOT in name
        has_name_none = any(r["attr_value"] == "NONE" and r["evidence_type"] == "NAME_KEYWORD" for r in pool)
        has_name_hot = any(r["attr_value"] == "HOT" and r["evidence_type"] == "NAME_KEYWORD" for r in pool)
        if has_name_none and not has_name_hot:
            return "NONE"
        return max((r["attr_value"] for r in pool), key=lambda v: SPICE_PRECEDENCE.get(v, 0))

    if attr_key == "portion_class":
        return max((r["attr_value"] for r in pool), key=lambda v: PORTION_PRECEDENCE.get(v, 0))

    if attr_key in ("is_spice_adjustable", "has_conflict"):
        return "1" if any(str(r["attr_value"]) == "1" for r in pool) else "0"

    return str(pool[-1]["attr_value"])


def reduce_and_persist(
    *,
    conn: sqlite3.Connection,
    mining_run_id: str,
    pipeline_version: str,
    rules_version: str,
    llm_model: str | None,
    input_snapshot_hash: str,
    guarded_evidence: list[dict],
    variant_meta: dict[tuple[str, str], dict],
    wilson_by_dish: dict[str, str | None],
    cuisine_rules: dict,
    review_features: dict[str, dict],
    run_stats: dict,
) -> dict:
    """Write mining_run, item_attribute_evidence, dish_filter_facets, restaurant_profile,
    and restaurant_review_features into SQLite atomically."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Group evidence by (target_id, attr_key)
    ev_by_variant_attr: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for rec in guarded_evidence:
        if rec["target_type"] == "VARIANT":
            ev_by_variant_attr[(rec["target_id"], rec["attr_key"])].append(rec)

    # Reduce all active variants -> facets rows
    facets_rows: list[tuple] = []
    reducer_derived_evidence: list[dict] = []
    portion_by_variant: dict[tuple[str, str], str] = {}
    halal_dishes_by_rest: dict[str, set[str]] = defaultdict(set)
    veg_dishes_by_rest: dict[str, set[str]] = defaultdict(set)
    total_dishes_by_rest: dict[str, set[str]] = defaultdict(set)

    for (did, vkey), vmeta in sorted(variant_meta.items()):
        rid = vmeta["restaurant_id"]
        tid = f"{did}:{vkey}"
        total_dishes_by_rest[rid].add(did)

        allergens = [_resolve_attr(ak, ev_by_variant_attr.get((tid, ak), [])) for ak in PEAL_ALLERGENS]
        proteins = [_resolve_attr(pk, ev_by_variant_attr.get((tid, pk), [])) for pk in PROTEIN_KEYS]
        certs = [_resolve_attr(ck, ev_by_variant_attr.get((tid, ck), [])) for ck in CERT_KEYS]
        has_offal = _resolve_attr("has_offal", ev_by_variant_attr.get((tid, "has_offal"), []))
        has_alcohol = _resolve_attr("has_alcohol", ev_by_variant_attr.get((tid, "has_alcohol"), []))
        spice_level = _resolve_attr("spice_level", ev_by_variant_attr.get((tid, "spice_level"), []))
        is_adj = int(_resolve_attr("is_spice_adjustable", ev_by_variant_attr.get((tid, "is_spice_adjustable"), [])) == "1")
        portion_class = _resolve_attr("portion_class", ev_by_variant_attr.get((tid, "portion_class"), []))
        has_conflict = int(_resolve_attr("has_conflict", ev_by_variant_attr.get((tid, "has_conflict"), [])) == "1")
        # Display-only summary flag ("at least one attribute on this variant was human-verified").
        # STRICT allergy/diet filtering MUST NEVER rely on `has_human_verified`; it must query
        # `facet_verification(release_id, dish_id, variant_key, attr_key)` for the exact attribute.
        has_human = int(
            any(
                r.get("review_state") == "HUMAN_VERIFIED"
                for ak in (*PEAL_ALLERGENS, *CERT_KEYS, *PROTEIN_KEYS)
                for r in ev_by_variant_attr.get((tid, ak), [])
            )
        )

        # Ensure wheat -> gluten consistency unless explicitly gluten_free MENU_LABEL without conflict
        wheat_idx = PEAL_ALLERGENS.index("allergen_wheat")
        gluten_idx = PEAL_ALLERGENS.index("allergen_gluten")
        if allergens[wheat_idx] == "CONFIRMED_PRESENT" and allergens[gluten_idx] == "UNKNOWN":
            allergens[gluten_idx] = "CONFIRMED_PRESENT"
        elif allergens[wheat_idx] == "LIKELY_PRESENT" and allergens[gluten_idx] == "UNKNOWN":
            allergens[gluten_idx] = "LIKELY_PRESENT"

        # Defense-in-depth marine allergen invariant (P0-A / Astra A4):
        # `protein_seafood IN ('PRESENT', 'LIKELY_PRESENT')` must have at least one positive marine allergen.
        # Only fill UNKNOWN marine groups (never overwrite an explicit HUMAN/MENU_LABEL CONFIRMED_ABSENT),
        # and emit traceable evidence records so item_attribute_evidence stays aligned with dish_filter_facets.
        seafood_idx = PROTEIN_KEYS.index("protein_seafood")
        fish_idx = PEAL_ALLERGENS.index("allergen_fish")
        crust_idx = PEAL_ALLERGENS.index("allergen_crustacea")
        moll_idx = PEAL_ALLERGENS.index("allergen_mollusc")
        marine_idxs = (fish_idx, crust_idx, moll_idx)
        if proteins[seafood_idx] in ("PRESENT", "LIKELY_PRESENT") and not any(
            allergens[idx] in ("CONFIRMED_PRESENT", "LIKELY_PRESENT") for idx in marine_idxs
        ):
            unknown_idxs = [idx for idx in marine_idxs if allergens[idx] == "UNKNOWN"]
            if unknown_idxs:
                for idx in unknown_idxs:
                    allergens[idx] = "LIKELY_PRESENT"
                    reducer_derived_evidence.append(
                        {
                            "target_type": "VARIANT",
                            "target_id": tid,
                            "canonical_ref": vmeta.get("canonical_ref"),
                            "attr_key": PEAL_ALLERGENS[idx],
                            "attr_value": "LIKELY_PRESENT",
                            "evidence_type": "DETERMINISTIC_CALC",
                            "evidence_ref": "guard_unspecified_seafood",
                            "confidence": 0.70,
                        }
                    )
            else:
                has_conflict = 1
                reducer_derived_evidence.append(
                    {
                        "target_type": "VARIANT",
                        "target_id": tid,
                        "canonical_ref": vmeta.get("canonical_ref"),
                        "attr_key": "has_conflict",
                        "attr_value": "1",
                        "evidence_type": "DETERMINISTIC_CALC",
                        "evidence_ref": "conflict:seafood_protein_vs_all_marine_absent",
                        "confidence": 1.0,
                    }
                )

        portion_by_variant[(did, vkey)] = portion_class

        # Track restaurant-level explicit menu dietary certifications (cert_halal / cert_vegetarian / cert_vegan)
        cert_veg, cert_vegan, cert_halal, _ = certs
        if cert_halal == "CONFIRMED_PRESENT":
            halal_dishes_by_rest[rid].add(did)
        if cert_veg in ("CONFIRMED_PRESENT", "OPTION_AVAILABLE") or cert_vegan in ("CONFIRMED_PRESENT", "OPTION_AVAILABLE"):
            veg_dishes_by_rest[rid].add(did)

        w_score = wilson_by_dish.get(did)
        facets_rows.append(
            (
                did,
                vkey,
                rid,
                *allergens,
                *proteins,
                *certs,
                has_offal,
                has_alcohol,
                spice_level,
                is_adj,
                portion_class,
                w_score,
                has_conflict,
                has_human,
                mining_run_id,
            )
        )

    # Compute per-channel single-person standard main-dish median prices now that portion_class is known!
    price_profiles = compute_restaurant_price_profiles(conn, portion_by_variant)

    # Build restaurant_profile rows (all 99 restaurants)
    rest_rows = cur.execute(
        "SELECT restaurant_id, name_original, venue_type, opening_hours_json FROM restaurants ORDER BY area_id, name_original"
    ).fetchall()
    profile_rows: list[tuple] = []
    for r in rest_rows:
        rid = r["restaurant_id"]
        cg, sc, vt = resolve_restaurant_cuisine(r["name_original"], r["venue_type"], cuisine_rules)
        oh = parse_opening_hours_profile(r["opening_hours_json"])
        pp = price_profiles[rid]

        n_halal = len(halal_dishes_by_rest.get(rid, set()))
        n_veg = len(veg_dishes_by_rest.get(rid, set()))
        n_tot = len(total_dishes_by_rest.get(rid, set()))

        # Halal venue status strictly from explicit menu labels (never reviews!)
        if n_halal >= 5 and n_tot > 0 and (n_halal / n_tot >= 0.5):
            halal_vs = "CONFIRMED_HALAL"
        elif n_halal >= 1:
            halal_vs = "HALAL_OPTIONS"
        else:
            halal_vs = "UNKNOWN"

        # Veg friendly status strictly from explicit menu labels
        if n_veg > 0 and n_tot > 0 and (n_veg / n_tot >= 0.9) and n_veg >= 5:
            veg_vs = "VEG_ONLY"
        elif n_veg >= 5:
            veg_vs = "MANY_OPTIONS"
        elif n_veg >= 1:
            veg_vs = "SOME_OPTIONS"
        else:
            veg_vs = "UNKNOWN"

        profile_rows.append(
            (
                rid,
                vt,
                cg,
                sc,
                oh["serves_lunch"],
                oh["serves_dinner"],
                oh["open_weekends"],
                oh["hours_parse_status"],
                pp["typical_main_price_delivery"],
                pp["typical_main_price_dinein"],
                pp["price_sample_size_delivery"],
                pp["price_sample_size_dinein"],
                pp["budget_tier"],
                halal_vs,
                veg_vs,
                mining_run_id,
            )
        )

    # Prepare deduplicated evidence rows for item_attribute_evidence (incl. reducer fallback evidence)
    ev_rows: list[tuple] = []
    seen_ev_ids: set[str] = set()
    for rec in (*guarded_evidence, *reducer_derived_evidence):
        eid = stable_ev_id(
            mining_run_id,
            rec["target_type"],
            rec["target_id"],
            rec["attr_key"],
            rec["attr_value"],
            rec["evidence_type"],
            str(rec.get("evidence_ref") or ""),
        )
        if eid in seen_ev_ids:
            continue
        seen_ev_ids.add(eid)
        ev_rows.append(
            (
                eid,
                rec["target_type"],
                rec["target_id"],
                rec.get("canonical_ref"),
                rec["attr_key"],
                rec["attr_value"],
                rec["evidence_type"],
                rec.get("evidence_ref"),
                f"{float(rec.get('confidence', 0.9)):.3f}",
                rec.get("review_state", "AUTO"),
                mining_run_id,
                now_iso,
            )
        )

    # Prepare restaurant_review_features rows
    rrf_rows: list[tuple] = []
    for r in rest_rows:
        rid = r["restaurant_id"]
        rf = review_features[rid]
        rrf_rows.append(
            (
                rid,
                rf["portion_signal"],
                rf["value_for_money"],
                rf["service_speed"],
                rf["solo_lunch_friendly"],
                rf["review_halal_mentioned"],
                rf["review_veg_mentioned"],
                rf["cash_only_mentioned"],
                rf["card_surcharge_mentioned"],
                rf["signature_dishes_json"],
                rf["raw_review_count"],
                rf["weighted_sample_size"],
                rf["oldest_bucket"],
                rf["newest_bucket"],
                rf["signal_reliability"],
                1,  # is_internal_only = 1 (Sprint 1 guard)
                mining_run_id,
            )
        )

    with conn:
        # Clear previous auto-mined projection tables (preserve HUMAN_VERIFIED evidence & its mining_run!)
        cur.execute("DELETE FROM dish_filter_facets")
        cur.execute("DELETE FROM restaurant_profile")
        cur.execute("DELETE FROM restaurant_review_features")
        cur.execute("DELETE FROM item_attribute_evidence WHERE review_state = 'AUTO'")

        # Upsert mining_run safely so same-day reruns never fail FK checks when HUMAN_VERIFIED rows exist
        cur.execute(
            """
            INSERT INTO mining_run (
                mining_run_id, pipeline_version, rules_version, llm_model,
                input_snapshot_hash, stats_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(mining_run_id) DO UPDATE SET
                pipeline_version = excluded.pipeline_version,
                rules_version = excluded.rules_version,
                llm_model = excluded.llm_model,
                input_snapshot_hash = excluded.input_snapshot_hash,
                stats_json = excluded.stats_json,
                created_at = excluded.created_at
            """,
            (
                mining_run_id,
                pipeline_version,
                rules_version,
                llm_model,
                input_snapshot_hash,
                json.dumps(run_stats, ensure_ascii=False),
                now_iso,
            ),
        )

        cur.executemany(
            """
            INSERT OR IGNORE INTO item_attribute_evidence (
                evidence_id, target_type, target_id, canonical_ref, attr_key, attr_value,
                evidence_type, evidence_ref, confidence, review_state, mining_run_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ev_rows,
        )

        cur.executemany(
            """
            INSERT INTO dish_filter_facets (
                dish_id, variant_key, restaurant_id,
                allergen_peanut, allergen_tree_nut, allergen_milk, allergen_egg,
                allergen_sesame, allergen_fish, allergen_crustacea, allergen_mollusc,
                allergen_soy, allergen_lupin, allergen_wheat, allergen_gluten,
                protein_pork, protein_beef, protein_chicken, protein_lamb_goat,
                protein_seafood, protein_other_poultry,
                cert_vegetarian, cert_vegan, cert_halal, cert_gluten_free,
                has_offal, has_alcohol, spice_level, is_spice_adjustable,
                portion_class, wilson_score, has_conflict, has_human_verified, mining_run_id
            ) VALUES (
                ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            facets_rows,
        )

        cur.executemany(
            """
            INSERT INTO restaurant_profile (
                restaurant_id, venue_type_normalized, cuisine_group, sub_cuisine,
                serves_lunch, serves_dinner, open_weekends, hours_parse_status,
                typical_main_price_delivery, typical_main_price_dinein,
                price_sample_size_delivery, price_sample_size_dinein,
                budget_tier, halal_venue_status, veg_friendly_status, mining_run_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            profile_rows,
        )

        cur.executemany(
            """
            INSERT INTO restaurant_review_features (
                restaurant_id, portion_signal, value_for_money, service_speed, solo_lunch_friendly,
                review_halal_mentioned, review_veg_mentioned, cash_only_mentioned, card_surcharge_mentioned,
                signature_dishes_json, raw_review_count, weighted_sample_size,
                oldest_bucket, newest_bucket, signal_reliability, is_internal_only, mining_run_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rrf_rows,
        )

        fk = cur.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(f"Foreign key violations after V4 reduction: {fk[:10]}")

    return {
        "evidence_rows": len(ev_rows),
        "dish_filter_facets_rows": len(facets_rows),
        "restaurant_profile_rows": len(profile_rows),
        "restaurant_review_features_rows": len(rrf_rows),
    }


def _sql_escape(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$", s):
        s = s.replace("T", " ").rstrip("Z")
    s = (
        s.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\0", "")
    )
    return f"'{s}'"


def export_all_v4_artifacts(
    *,
    ann_conn: sqlite3.Connection,
    repo_root: Path,
    out_mysql_path: Path,
    out_csv_dir: Path,
    canonical_base_sqlite: Path,
    canonical_out_sqlite: Path,
) -> None:
    """Export MySQL 8.4 V3+V4 SQL dump, UTF-8-BOM CSVs for all tables, and V1+V2+V3+V4 canonical SQLite."""
    all_tables = [
        "dish_type_taxonomy",
        "restaurants",
        "menu_image_cv_annotations",
        "dishes",
        "prices",
        "delivery_ubereats",
        "dine_in_google_maps",
        "channel_fee_observation",
        "mining_run",
        "item_attribute_evidence",
        "dish_filter_facets",
        "restaurant_profile",
        "restaurant_review_features",
    ]

    # 1. Export CSVs
    out_csv_dir.mkdir(parents=True, exist_ok=True)
    cur = ann_conn.cursor()
    for tbl in all_tables:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
        rows = cur.execute(f'SELECT * FROM "{tbl}"').fetchall()
        fp = out_csv_dir / f"{tbl}.csv"
        with fp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)

    # 2. Export standalone MySQL 8.4 dump (V3 + V4 + standalone V5 safety parity DDL + INSERT IGNORE)
    # NOTE: Authoritative application schema is Flyway V1-V9 under services/business-api.
    v4_mysql_ddl = load_mysql_v4_ddl(repo_root)
    standalone_v5_ddl = """
-- === Standalone V5 Safety Parity (authoritative app schema: Flyway V1-V9) ===
ALTER TABLE prices
    MODIFY COLUMN price_condition VARCHAR(32) COLLATE utf8mb4_0900_bin NOT NULL DEFAULT 'UNKNOWN',
    ADD CONSTRAINT chk_prices_condition CHECK (price_condition IN ('UNKNOWN','STANDARD','GUEST','TIME_WINDOW','MEMBER_ONLY','PROMO'));

CREATE TABLE IF NOT EXISTS facet_verification (
    release_id VARCHAR(64) NOT NULL,
    dish_id VARCHAR(64) COLLATE utf8mb4_0900_bin NOT NULL,
    variant_key VARCHAR(128) COLLATE utf8mb4_0900_bin NOT NULL,
    attr_key VARCHAR(48) COLLATE utf8mb4_0900_bin NOT NULL,
    verified_value VARCHAR(20) NOT NULL,
    verified_by VARCHAR(64) NOT NULL,
    verified_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    evidence_ref VARCHAR(256) NOT NULL,
    PRIMARY KEY (release_id, dish_id, variant_key, attr_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
""".strip()
    lines = [
        "-- Standalone annotated export (V3 + V4 + V5 safety parity). Authoritative service schema: Flyway V1-V9.",
        V3_MYSQL_DDL.strip(),
        "",
        "-- === Flyway V4 Enrichment & Phase 0 Tables ===",
        v4_mysql_ddl.strip(),
        "",
        standalone_v5_ddl,
        "",
        "SET FOREIGN_KEY_CHECKS = 0;",
        "SET NAMES utf8mb4;",
        "",
    ]
    for tbl in all_tables:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
        rows = cur.execute(f'SELECT * FROM "{tbl}"').fetchall()
        lines.append(f"-- Table: {tbl} ({len(rows)} rows)")
        if not rows:
            continue
        col_list = ", ".join(f"`{c}`" for c in cols)
        for i in range(0, len(rows), 100):
            chunk = rows[i : i + 100]
            vals_sql = ["(" + ", ".join(_sql_escape(v) for v in row) + ")" for row in chunk]
            lines.append(f"INSERT IGNORE INTO `{tbl}` ({col_list}) VALUES\n" + ",\n".join(vals_sql) + ";")
        lines.append("")
    lines.append("SET FOREIGN_KEY_CHECKS = 1;")
    tmp_mysql = out_mysql_path.with_suffix(".sql.tmp")
    tmp_mysql.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp_mysql, out_mysql_path)

    # 3. Rebuild enriched V1+V2+V3+V4+V5 canonical SQLite atomically via temp file
    if canonical_base_sqlite.exists():
        from services.annotation.schema import SQLITE_DDL as V3_SQLITE_DDL

        tmp_canonical = canonical_out_sqlite.with_suffix(".sqlite.tmp")
        shutil.copy2(canonical_base_sqlite, tmp_canonical)
        can = sqlite3.connect(tmp_canonical)
        try:
            can.executescript(V3_SQLITE_DDL)
            apply_sqlite_v5_migration(can)
            ann_path = ann_conn.execute("PRAGMA database_list").fetchone()[2]
            can.execute("ATTACH DATABASE ? AS ann", (ann_path,))
            for tbl in all_tables:
                can.execute(f'DELETE FROM "{tbl}"')
                can.execute(f'INSERT INTO "{tbl}" SELECT * FROM ann."{tbl}"')
            ann_has_fv = ann_conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='facet_verification'"
            ).fetchone()
            if ann_has_fv:
                can.execute('DELETE FROM "facet_verification"')
                can.execute('INSERT INTO "facet_verification" SELECT * FROM ann."facet_verification"')
            # Keep V1/V2 branch cuisine & menu_image category enrichments synced
            can.execute(
                """
                UPDATE branch
                SET cuisine_tags_json = (SELECT r.cuisine_tags_json FROM ann.restaurants r WHERE r.restaurant_id = branch.branch_id)
                WHERE (cuisine_tags_json IS NULL OR cuisine_tags_json = '[]')
                  AND EXISTS (SELECT 1 FROM ann.restaurants r WHERE r.restaurant_id = branch.branch_id AND r.cuisine_tags_json IS NOT NULL)
                """
            )
            can.execute(
                """
                UPDATE menu_image
                SET image_category = (
                    SELECT CASE m.image_category
                        WHEN 'MENU_PRICE_LIST' THEN 'MENU'
                        WHEN 'MENU_NO_PRICE' THEN 'MENU'
                        WHEN 'DISH_PHOTO' THEN 'DISH'
                        WHEN 'DRINK_PHOTO' THEN 'DISH'
                        WHEN 'STOREFRONT' THEN 'STOREFRONT'
                        ELSE 'OTHER'
                    END
                    FROM ann.menu_image_cv_annotations m
                    WHERE m.menu_image_id = menu_image.menu_image_id
                )
                WHERE EXISTS (SELECT 1 FROM ann.menu_image_cv_annotations m WHERE m.menu_image_id = menu_image.menu_image_id)
                """
            )
            can.commit()
            can.execute("DETACH DATABASE ann")
        finally:
            can.close()
        os.replace(tmp_canonical, canonical_out_sqlite)

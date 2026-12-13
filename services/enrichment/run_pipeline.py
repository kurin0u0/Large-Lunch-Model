"""End-to-end deterministic data mining & dietary/allergen enrichment runner (V5).

Stages:
  Phase 0 -> Checksummed SQLite V4+V5 migration + P0-1..P0-6 foundation cleanup
  Tier 1  -> Deterministic parsers (hours, cuisines, Wilson score, MENU_LABEL, review decay)
  Tier 2  -> Variant-level rule engine (12 FSANZ PEAL allergens, 6 proteins, spice, portion, 8-trap masks)
  Tier 3  -> Compliance-gated LLM check (disabled when llm_processing_allowed != 'ALLOWED')
  Guard   -> Code-level hard safety invariants (0 unverified ABSENT/certs, 0 low-OCR labels, 0 PII)
  Reduce  -> Deterministic evidence reduction -> SQLite + standalone MySQL 8.4 .sql + CSVs + canonical SQLite
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.enrichment.guard import enforce_evidence_guards, validate_review_features_guard
from services.enrichment.migrate import apply_sqlite_v5_migration
from services.enrichment.phase0 import run_phase0
from services.enrichment.reduce import export_all_v4_artifacts, reduce_and_persist
from services.enrichment.tier1 import (
    compute_restaurant_review_features,
    extract_menu_label_evidence,
    load_cuisine_rules,
    resolve_restaurant_cuisine,
    wilson_lower_bound,
)
from services.enrichment.tier2 import (
    CERT_KEYS,
    PEAL_ALLERGENS,
    PROTEIN_KEYS,
    RuleEngine,
    compute_restaurant_type_medians,
)
from services.enrichment.tier3_llm import run_tier3_if_allowed

PIPELINE_VERSION = "v5.0.0-neon"
ANNOTATED_DIR = REPO_ROOT / "data" / "annotated"
ENRICH_DIR = ANNOTATED_DIR / "enrichment"
ANN_SQLITE = ANNOTATED_DIR / "large_lunch_annotated.sqlite"
CANONICAL_LOCAL_SQLITE = REPO_ROOT / "data" / "exports" / "large_lunch_local.sqlite"
CANONICAL_OUT_SQLITE = REPO_ROOT / "data" / "exports" / "large_lunch_annotated_canonical.sqlite"
OUT_MYSQL = ANNOTATED_DIR / "large_lunch_annotated_mysql.sql"
OUT_CSV_DIR = ANNOTATED_DIR / "csv"
OUT_REPORT_JSON = ENRICH_DIR / "enrichment_run_report.json"


def compute_input_snapshot_hash(conn: sqlite3.Connection, rules_version: str = "") -> str:
    """Deterministic content digest over ordered source rows (not just row counts) + rules_version."""
    h = hashlib.sha256()
    h.update(f"rules:{rules_version};".encode("utf-8"))
    for query in (
        "SELECT restaurant_id, name_original, venue_type, opening_hours_json FROM restaurants ORDER BY restaurant_id",
        "SELECT dish_id, restaurant_id, name_original, name_zh, name_en, dish_type, description, menu_label_raw_json FROM dishes ORDER BY dish_id",
        "SELECT price_id, dish_id, variant_key, variant_label, base_price, price_status, price_condition, source_channel FROM prices ORDER BY price_id",
    ):
        for row in conn.execute(query):
            h.update(json.dumps(list(row), ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            h.update(b"\n")
    return h.hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> int:
    ENRICH_DIR.mkdir(parents=True, exist_ok=True)

    ann = sqlite3.connect(ANN_SQLITE)
    ann.row_factory = sqlite3.Row
    can = sqlite3.connect(CANONICAL_LOCAL_SQLITE)
    can.row_factory = sqlite3.Row

    # 1. Apply checksummed V4 + V5 SQLite migrations (P0-7 + P0-C/P0-D parity)
    mig_res = apply_sqlite_v5_migration(ann)

    # 2. Run Phase 0 cleanup (P0-1..P0-6)
    p0_metrics = run_phase0(ann)

    # 3. Load versioned rules & compute content-based snapshot hash
    cuisine_rules = load_cuisine_rules()
    engine = RuleEngine()
    rules_version = f"allergens:{engine.version}|cuisines:{cuisine_rules.get('version', '1.0.0')}"
    snapshot_hash = compute_input_snapshot_hash(ann, rules_version=rules_version)

    # Map restaurant -> cuisine_group
    rest_cuisine_group: dict[str, str] = {}
    for r in ann.execute("SELECT restaurant_id, name_original, venue_type FROM restaurants"):
        cg, _, _ = resolve_restaurant_cuisine(r["name_original"], r["venue_type"], cuisine_rules)
        rest_cuisine_group[r["restaurant_id"]] = cg

    # Map menu_image_id -> ocr_quality
    img_ocr_quality = {
        r["menu_image_id"]: r["ocr_quality"]
        for r in ann.execute("SELECT menu_image_id, ocr_quality FROM menu_image_cv_annotations")
    }

    # Compute Wilson scores from Uber Eats delivery_ubereats ratings
    wilson_by_dish: dict[str, str | None] = {}
    for r in ann.execute(
        "SELECT dish_id, thumbs_up_pct, rating_count FROM delivery_ubereats WHERE rating_count IS NOT NULL AND rating_count > 0"
    ):
        ws = wilson_lower_bound(r["thumbs_up_pct"], r["rating_count"])
        if ws is not None:
            prev = wilson_by_dish.get(r["dish_id"])
            if prev is None or float(ws) > float(prev):
                wilson_by_dish[r["dish_id"]] = ws

    # Compute intra-restaurant type medians for outlier portion detection
    rest_type_medians = compute_restaurant_type_medians(ann)

    # Build active (dish_id, variant_key) universe from prices (excluding is_placeholder = 1)
    variant_rows = ann.execute(
        """
        SELECT
            p.dish_id,
            p.variant_key,
            MAX(p.variant_label) AS variant_label,
            p.restaurant_id,
            MAX(p.canonical_offer_id) AS canonical_offer_id,
            MAX(p.base_price_cents) AS max_price_cents,
            MAX(p.source_menu_image_id) AS price_menu_image_id,
            d.name_original,
            d.name_zh,
            d.name_en,
            d.dish_type,
            d.original_category,
            d.description,
            d.menu_label_raw_json,
            d.canonical_menu_item_id,
            d.source_menu_image_id AS dish_menu_image_id
        FROM prices p
        JOIN dishes d ON d.dish_id = p.dish_id
        WHERE p.is_placeholder = 0
        GROUP BY p.dish_id, p.variant_key
        ORDER BY p.restaurant_id, p.dish_id, p.variant_key
        """
    ).fetchall()

    # Also capture cross-channel descriptions from delivery_ubereats & dine_in_google_maps for conflict checks
    ch_descs_by_dish: dict[str, list[str]] = defaultdict(list)
    for r in ann.execute("SELECT dish_id, description FROM delivery_ubereats WHERE description IS NOT NULL"):
        ch_descs_by_dish[r["dish_id"]].append(r["description"])
    for r in ann.execute("SELECT dish_id, description FROM dine_in_google_maps WHERE description IS NOT NULL"):
        ch_descs_by_dish[r["dish_id"]].append(r["description"])

    tier1_evidence: list[dict] = []
    tier2_evidence: list[dict] = []
    variant_meta: dict[tuple[str, str], dict] = {}

    for vr in variant_rows:
        did = vr["dish_id"]
        vkey = vr["variant_key"]
        rid = vr["restaurant_id"]
        canonical_ref = vr["canonical_offer_id"] or vr["canonical_menu_item_id"]
        src_img = vr["price_menu_image_id"] or vr["dish_menu_image_id"]
        ocr_q = img_ocr_quality.get(src_img) if src_img else None

        variant_meta[(did, vkey)] = {"restaurant_id": rid, "canonical_ref": canonical_ref}

        # Combine dish description with any secondary channel description (cross-channel consistency!)
        all_descs = list(dict.fromkeys([d for d in [vr["description"], *ch_descs_by_dish.get(did, [])] if d]))
        merged_desc = " | ".join(all_descs) if all_descs else None

        # Tier 1: Explicit MENU_LABEL extraction
        t1_ev = extract_menu_label_evidence(
            dish_id=did,
            variant_key=vkey,
            canonical_ref=canonical_ref,
            name_original=vr["name_original"],
            description=merged_desc,
            variant_label=vr["variant_label"],
            menu_label_raw_json=vr["menu_label_raw_json"],
            ocr_quality=ocr_q,
            source_menu_image_id=src_img,
        )
        tier1_evidence.extend(t1_ev)

        has_veg_lbl = any(
            e["attr_key"] in ("cert_vegetarian", "cert_vegan") and e["attr_value"] == "CONFIRMED_PRESENT"
            for e in t1_ev
        )
        has_vegan_lbl = any(
            e["attr_key"] == "cert_vegan" and e["attr_value"] == "CONFIRMED_PRESENT"
            for e in t1_ev
        )
        has_gf_lbl = any(
            e["attr_key"] == "cert_gluten_free" and e["attr_value"] == "CONFIRMED_PRESENT"
            for e in t1_ev
        )

        # Tier 2: Variant-aware deterministic rules + 8 semantic trap masks + cuisine priors
        t2_ev = engine.extract_variant_evidence(
            dish_id=did,
            variant_key=vkey,
            variant_label=vr["variant_label"],
            canonical_ref=canonical_ref,
            name_original=vr["name_original"],
            name_zh=vr["name_zh"],
            name_en=vr["name_en"],
            description=merged_desc,
            original_category=vr["original_category"],
            dish_type=vr["dish_type"],
            cuisine_group=rest_cuisine_group.get(rid, "UNKNOWN"),
            base_price_cents=vr["max_price_cents"],
            rest_type_median_cents=rest_type_medians.get((rid, vr["dish_type"])),
            has_explicit_vegan_or_veg_label=has_veg_lbl,
            has_explicit_vegan_label=has_vegan_lbl,
            has_explicit_gf_label=has_gf_lbl,
        )
        tier2_evidence.extend(t2_ev)

    # Tier 3: Compliance-gated LLM (strictly skipped when llm_processing_allowed != 'ALLOWED')
    tier3_evidence, tier3_gate = run_tier3_if_allowed(can)

    # Save pure JSONL intermediate outputs (Opus §4.4: reproducible, diffable!)
    write_jsonl(ENRICH_DIR / "tier1_evidence.jsonl", tier1_evidence)
    write_jsonl(ENRICH_DIR / "tier2_evidence.jsonl", tier2_evidence)

    # Guard: Enforce hard safety invariants before reduction; preserve any existing HUMAN_VERIFIED evidence
    existing_human = [
        dict(r)
        for r in ann.execute(
            """
            SELECT target_type, target_id, canonical_ref, attr_key, attr_value,
                   evidence_type, evidence_ref, CAST(confidence AS REAL) AS confidence, review_state
            FROM item_attribute_evidence
            WHERE review_state = 'HUMAN_VERIFIED'
            """
        )
    ]
    combined_raw = existing_human + tier1_evidence + tier2_evidence + tier3_evidence
    guarded_evidence, guard_stats = enforce_evidence_guards(combined_raw)
    write_jsonl(ENRICH_DIR / "guarded_evidence.jsonl", guarded_evidence)

    # Deterministic time-decayed review ranking features (internal only, zero PII, zero LLM)
    review_features = compute_restaurant_review_features(ann, can, half_life_months=18.0)
    review_guard = validate_review_features_guard(review_features, ann)

    mining_run_id = f"run_v5_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{snapshot_hash[:8]}"
    run_stats = {
        "migration": mig_res,
        "phase0": p0_metrics,
        "tier1_evidence": len(tier1_evidence),
        "tier2_evidence": len(tier2_evidence),
        "tier3_gate": tier3_gate,
        "guard": guard_stats,
        "review_guard": review_guard,
    }

    # Reduce & persist into annotated SQLite
    reduce_counts = reduce_and_persist(
        conn=ann,
        mining_run_id=mining_run_id,
        pipeline_version=PIPELINE_VERSION,
        rules_version=rules_version,
        llm_model=tier3_gate.get("llm_model"),
        input_snapshot_hash=snapshot_hash,
        guarded_evidence=guarded_evidence,
        variant_meta=variant_meta,
        wilson_by_dish=wilson_by_dish,
        cuisine_rules=cuisine_rules,
        review_features=review_features,
        run_stats=run_stats,
    )

    # Export MySQL 8.4 .sql + CSVs + V1+V2+V3+V4 canonical SQLite
    export_all_v4_artifacts(
        ann_conn=ann,
        repo_root=REPO_ROOT,
        out_mysql_path=OUT_MYSQL,
        out_csv_dir=OUT_CSV_DIR,
        canonical_base_sqlite=CANONICAL_LOCAL_SQLITE,
        canonical_out_sqlite=CANONICAL_OUT_SQLITE,
    )

    # Summarize distributions for reporting
    summary = {
        "mining_run_id": mining_run_id,
        "pipeline_version": PIPELINE_VERSION,
        "rules_version": rules_version,
        "migration": mig_res,
        "phase0": p0_metrics,
        "tier3_gate": tier3_gate,
        "guard": guard_stats,
        "review_guard": review_guard,
        "reduce_counts": reduce_counts,
        "cuisine_group_dist": [
            dict(r)
            for r in ann.execute(
                "SELECT cuisine_group, COUNT(*) cnt FROM restaurant_profile GROUP BY cuisine_group ORDER BY cnt DESC"
            )
        ],
        "chinese_sub_cuisine_dist": [
            dict(r)
            for r in ann.execute(
                "SELECT sub_cuisine, COUNT(*) cnt FROM restaurant_profile WHERE cuisine_group='CHINESE' GROUP BY sub_cuisine ORDER BY cnt DESC"
            )
        ],
        "budget_tier_dist": [
            dict(r)
            for r in ann.execute(
                "SELECT budget_tier, COUNT(*) cnt FROM restaurant_profile GROUP BY budget_tier ORDER BY cnt DESC"
            )
        ],
        "hours_summary": dict(
            ann.execute(
                """
                SELECT
                    SUM(CASE WHEN hours_parse_status='PARSED' THEN 1 ELSE 0 END) AS parsed,
                    SUM(CASE WHEN hours_parse_status='PARTIAL' THEN 1 ELSE 0 END) AS partial,
                    SUM(CASE WHEN hours_parse_status='MISSING' THEN 1 ELSE 0 END) AS missing,
                    SUM(CASE WHEN serves_lunch=1 THEN 1 ELSE 0 END) AS serves_lunch,
                    SUM(CASE WHEN serves_dinner=1 THEN 1 ELSE 0 END) AS serves_dinner,
                    SUM(CASE WHEN open_weekends=1 THEN 1 ELSE 0 END) AS open_weekends
                FROM restaurant_profile
                """
            ).fetchone()
        ),
        "allergen_summary": {
            ak: {
                r[0]: r[1]
                for r in ann.execute(f"SELECT {ak}, COUNT(*) FROM dish_filter_facets GROUP BY {ak}")
            }
            for ak in PEAL_ALLERGENS
        },
        "protein_summary": {
            pk: {
                r[0]: r[1]
                for r in ann.execute(f"SELECT {pk}, COUNT(*) FROM dish_filter_facets GROUP BY {pk}")
            }
            for pk in PROTEIN_KEYS
        },
        "cert_summary": {
            ck: {
                r[0]: r[1]
                for r in ann.execute(f"SELECT {ck}, COUNT(*) FROM dish_filter_facets GROUP BY {ck}")
            }
            for ck in CERT_KEYS
        },
        "spice_summary": {
            r[0]: r[1] for r in ann.execute("SELECT spice_level, COUNT(*) FROM dish_filter_facets GROUP BY spice_level")
        },
        "portion_summary": {
            r[0]: r[1] for r in ann.execute("SELECT portion_class, COUNT(*) FROM dish_filter_facets GROUP BY portion_class")
        },
        "wilson_scored_variants": ann.execute(
            "SELECT COUNT(*) FROM dish_filter_facets WHERE wilson_score IS NOT NULL"
        ).fetchone()[0],
        "conflict_variants": ann.execute(
            "SELECT COUNT(*) FROM dish_filter_facets WHERE has_conflict = 1"
        ).fetchone()[0],
        "review_reliability_dist": {
            r[0]: r[1]
            for r in ann.execute(
                "SELECT signal_reliability, COUNT(*) FROM restaurant_review_features GROUP BY signal_reliability"
            )
        },
    }
    OUT_REPORT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    ann.close()
    can.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Synthetic end-to-end regression tests for V5 data mining P0 fixes (P0-A, P0-C, P0-D).

All tests use isolated in-memory SQLite databases and require no local production files.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sqlite3
import pytest

from services.annotation.schema import SQLITE_DDL as V3_SQLITE_DDL
from services.enrichment.guard import enforce_evidence_guards
from services.enrichment.migrate import apply_sqlite_v5_migration
from services.enrichment.phase0 import run_phase0
from services.enrichment.reduce import reduce_and_persist
from services.enrichment.strict_filter import strict_filter_variants
from services.enrichment.tier1 import (
    compute_restaurant_price_profiles,
    extract_menu_label_evidence,
    load_cuisine_rules,
)
from services.enrichment.tier2 import RuleEngine, compute_restaurant_type_medians

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_import_catalog():
    spec = importlib.util.spec_from_file_location(
        "import_catalog_mod",
        REPO_ROOT / "tools" / "catalog-release" / "import_catalog.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _make_v5_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(V3_SQLITE_DDL)
    apply_sqlite_v5_migration(conn)
    now = "2026-12-13T00:00:00Z"
    conn.execute(
        "INSERT INTO dish_type_taxonomy VALUES ('CURRY', '咖喱', 'Curry', ''), ('SUSHI_SASHIMI', '寿司刺身', 'Sushi', ''), ('NOODLES', '面食', 'Noodles', ''), ('STIR_FRY_MAIN', '炒菜', 'Stir Fry', '')"
    )
    conn.execute(
        """
        INSERT INTO restaurants (
            restaurant_id, name_original, area_id, suburb, postcode, created_at, updated_at
        ) VALUES ('r1', 'Demo Bistro', 'sydney_kingsford', 'Kingsford', '2032', ?, ?)
        """,
        (now, now),
    )
    conn.commit()
    return conn


# ==============================================================================
# P0-A: Sashimi / Sushi / Fish / Shellfish regression + reducer invariant
# ==============================================================================
@pytest.mark.parametrize(
    "name,desc,variant,expected_vals",
    [
        ("Sashimi Twelve", "12 pcs assorted sashimi. chirashi tartare", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sashimi Twenty-One (GF)(H)", "21 pcs assorted sashimi", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Assorted Sushi and Sashimi", "", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Chirashi Don Set", "", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Mixed Sashimi Ceviche", "", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sushi & Sashimi Combination", "chef's selection of sushi & sashimi", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("T-Scallop Sashimi", "6pcs of Scallop Sashimi", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sashimi", "Choice of Small or Medium.", "12PC", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sashimi", "Choice of Small or Medium.", "7PC", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sushi, Sashimi and Roll", "Choice of Small or Medium.", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sashimi Moriawase", "Chef selection of sashimi mix (15pcs)", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Chirashi Bento Box", "", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Niji Salad", "mixed sashimi, green salad, miso dressing", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Platter D", "47pcs, nigiri, sashimi and ships", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Sushi Ten", "10 pcs assorted sushi", "REGULAR", {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}),
        ("Salmone Pasta", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("Maguro Sushi Nigiri", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("T-Crabstick Sushi", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("WONTONS & FISHBALLS SOUP NOODLES", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("XN08 Chicken Soup w Wonton & Fishballs (I)", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("Chinese Broccoli with Dried Flatfish", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("SPICY WHOLE FLOUNDER", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("鲮鱼油麦菜", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("招牌马来国民椰浆饭+煎蛋+青瓜+炸鱼仔+花生", "", "REGULAR", {"CONFIRMED_PRESENT"}),
        ("8. Gyokai Black", "", "REGULAR", {"LIKELY_PRESENT"}),
        ("Siomay Batagor", "", "REGULAR", {"LIKELY_PRESENT"}),
        ("68. Fresh Chilli & Basil", "", "MIXED_SEAFOOD", {"LIKELY_PRESENT"}),
    ],
)
def test_p0_a_sashimi_fish_and_seafood_variants_never_absent_or_unknown(
    name: str, desc: str, variant: str, expected_vals: set[str]
) -> None:
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"
    conn.execute(
        """
        INSERT INTO dishes (
            dish_id, restaurant_id, area_id, name_original, normalized_name_key,
            dish_type, dish_type_zh, description, source_channels, extraction_method,
            created_at, updated_at
        ) VALUES ('d1', 'r1', 'sydney_kingsford', ?, 'k1', 'SUSHI_SASHIMI', '寿司刺身', ?, 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)
        """,
        (name, desc or None, now, now),
    )
    conn.commit()

    engine = RuleEngine()
    t1 = extract_menu_label_evidence(
        dish_id="d1",
        variant_key=variant,
        canonical_ref=None,
        name_original=name,
        description=desc or None,
        variant_label=None if variant == "REGULAR" else variant.replace("_", " ").title(),
        menu_label_raw_json=None,
        ocr_quality="HIGH",
        source_menu_image_id=None,
    )
    t2 = engine.extract_variant_evidence(
        dish_id="d1",
        variant_key=variant,
        variant_label=None if variant == "REGULAR" else variant.replace("_", " ").title(),
        canonical_ref=None,
        name_original=name,
        name_zh=None,
        name_en=None,
        description=desc or None,
        original_category=None,
        dish_type="SUSHI_SASHIMI",
        cuisine_group="JAPANESE",
    )
    guarded, _ = enforce_evidence_guards(t1 + t2)
    reduce_and_persist(
        conn=conn,
        mining_run_id="run_test_p0a",
        pipeline_version="v5.0.0-neon",
        rules_version=f"allergens:{engine.version}",
        llm_model=None,
        input_snapshot_hash="0" * 64,
        guarded_evidence=guarded,
        variant_meta={("d1", variant): {"restaurant_id": "r1", "canonical_ref": None}},
        wilson_by_dish={},
        cuisine_rules=load_cuisine_rules(),
        review_features={
            "r1": {
                "portion_signal": "UNKNOWN",
                "value_for_money": "UNKNOWN",
                "service_speed": "UNKNOWN",
                "solo_lunch_friendly": "UNKNOWN",
                "review_halal_mentioned": 0,
                "review_veg_mentioned": 0,
                "cash_only_mentioned": 0,
                "card_surcharge_mentioned": 0,
                "signature_dishes_json": None,
                "raw_review_count": 0,
                "weighted_sample_size": "0.00",
                "oldest_bucket": None,
                "newest_bucket": None,
                "signal_reliability": "NONE",
            }
        },
        run_stats={},
    )
    row = conn.execute(
        "SELECT allergen_fish FROM dish_filter_facets WHERE dish_id='d1' AND variant_key=?",
        (variant,),
    ).fetchone()
    assert row is not None
    assert row["allergen_fish"] in expected_vals
    assert row["allergen_fish"] != "CONFIRMED_ABSENT"
    conn.close()


def test_p0_a_shellfish_and_crawfish_detection_even_on_vegetable_variant() -> None:
    t1 = extract_menu_label_evidence(
        dish_id="d_satay",
        variant_key="VEGETABLE",
        canonical_ref=None,
        name_original="Satay Sauce (Contains Shellfish)",
        description="Choice of Protein/Vegetables. Contains Shellfish.",
        variant_label="Vegetable",
        menu_label_raw_json='["contains_shellfish"]',
        ocr_quality="HIGH",
        source_menu_image_id=None,
    )
    guarded, _ = enforce_evidence_guards(t1)
    pairs = {(r["attr_key"], r["attr_value"]) for r in guarded}
    assert ("allergen_crustacea", "CONFIRMED_PRESENT") in pairs
    assert ("allergen_mollusc", "LIKELY_PRESENT") in pairs

    engine = RuleEngine()
    ev_craw = engine.extract_variant_evidence(
        dish_id="d_craw",
        variant_key="REGULAR",
        variant_label=None,
        canonical_ref=None,
        name_original="SPICY CRAWFISH",
        name_zh=None,
        name_en=None,
        description=None,
        original_category=None,
        dish_type="STIR_FRY_MAIN",
        cuisine_group="CHINESE",
    )
    assert ("allergen_crustacea", "CONFIRMED_PRESENT") in {(e["attr_key"], e["attr_value"]) for e in ev_craw}


def test_p0_a_reducer_enforces_marine_fallback_even_without_guard() -> None:
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"
    conn.execute(
        """
        INSERT INTO dishes (
            dish_id, restaurant_id, area_id, name_original, normalized_name_key,
            dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at
        ) VALUES ('d_sf', 'r1', 'sydney_kingsford', 'Chef Special', 'k1', 'STIR_FRY_MAIN', '炒菜', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now),
    )
    conn.commit()

    # Pass unguarded seafood protein directly to reduce_and_persist to verify defense-in-depth
    reduce_and_persist(
        conn=conn,
        mining_run_id="run_test_sf",
        pipeline_version="v5.0.0-neon",
        rules_version="test",
        llm_model=None,
        input_snapshot_hash="1" * 64,
        guarded_evidence=[
            {
                "target_type": "VARIANT",
                "target_id": "d_sf:SEAFOOD",
                "attr_key": "protein_seafood",
                "attr_value": "PRESENT",
                "evidence_type": "HUMAN",
                "evidence_ref": "manual-seafood",
                "confidence": 1.0,
                "review_state": "HUMAN_VERIFIED",
            }
        ],
        variant_meta={("d_sf", "SEAFOOD"): {"restaurant_id": "r1", "canonical_ref": None}},
        wilson_by_dish={},
        cuisine_rules=load_cuisine_rules(),
        review_features={
            "r1": {
                "portion_signal": "UNKNOWN",
                "value_for_money": "UNKNOWN",
                "service_speed": "UNKNOWN",
                "solo_lunch_friendly": "UNKNOWN",
                "review_halal_mentioned": 0,
                "review_veg_mentioned": 0,
                "cash_only_mentioned": 0,
                "card_surcharge_mentioned": 0,
                "signature_dishes_json": None,
                "raw_review_count": 0,
                "weighted_sample_size": "0.00",
                "oldest_bucket": None,
                "newest_bucket": None,
                "signal_reliability": "NONE",
            }
        },
        run_stats={},
    )
    row = conn.execute(
        "SELECT allergen_fish, allergen_crustacea, allergen_mollusc FROM dish_filter_facets WHERE dish_id='d_sf'"
    ).fetchone()
    assert dict(row) == {
        "allergen_fish": "LIKELY_PRESENT",
        "allergen_crustacea": "LIKELY_PRESENT",
        "allergen_mollusc": "LIKELY_PRESENT",
    }
    conn.close()


# ==============================================================================
# P0-C: Per-attribute facet_verification (STRICT rejects AUTO CONFIRMED_ABSENT
#       even when protein_chicken is human-verified and has_human_verified = 1)
# ==============================================================================
def test_p0_c_strict_rejects_auto_peanut_absent_when_only_protein_chicken_is_verified() -> None:
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"
    conn.execute(
        """
        INSERT INTO dishes (
            dish_id, restaurant_id, area_id, name_original, normalized_name_key,
            dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at
        ) VALUES ('d_curry', 'r1', 'sydney_kingsford', 'Chicken Curry (Peanut Free)', 'k_curry', 'CURRY', '咖喱', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now),
    )
    conn.commit()

    # Variant has AUTO MENU_LABEL allergen_peanut=CONFIRMED_ABSENT AND HUMAN_VERIFIED protein_chicken=PRESENT
    evidence = [
        {
            "target_type": "VARIANT",
            "target_id": "d_curry:CHICKEN",
            "attr_key": "allergen_peanut",
            "attr_value": "CONFIRMED_ABSENT",
            "evidence_type": "MENU_LABEL",
            "evidence_ref": "lbl_nf_peanut|text|ocr:HIGH",
            "confidence": 0.95,
            "review_state": "AUTO",
        },
        {
            "target_type": "VARIANT",
            "target_id": "d_curry:CHICKEN",
            "attr_key": "protein_chicken",
            "attr_value": "PRESENT",
            "evidence_type": "HUMAN",
            "evidence_ref": "human-review-chicken-1",
            "confidence": 1.0,
            "review_state": "HUMAN_VERIFIED",
        },
    ]
    reduce_and_persist(
        conn=conn,
        mining_run_id="run_test_p0c",
        pipeline_version="v5.0.0-neon",
        rules_version="test",
        llm_model=None,
        input_snapshot_hash="2" * 64,
        guarded_evidence=evidence,
        variant_meta={("d_curry", "CHICKEN"): {"restaurant_id": "r1", "canonical_ref": None}},
        wilson_by_dish={},
        cuisine_rules=load_cuisine_rules(),
        review_features={
            "r1": {
                "portion_signal": "UNKNOWN",
                "value_for_money": "UNKNOWN",
                "service_speed": "UNKNOWN",
                "solo_lunch_friendly": "UNKNOWN",
                "review_halal_mentioned": 0,
                "review_veg_mentioned": 0,
                "cash_only_mentioned": 0,
                "card_surcharge_mentioned": 0,
                "signature_dishes_json": None,
                "raw_review_count": 0,
                "weighted_sample_size": "0.00",
                "oldest_bucket": None,
                "newest_bucket": None,
                "signal_reliability": "NONE",
            }
        },
        run_stats={},
    )

    # Confirm display-only flag is 1 and wide facet carries AUTO CONFIRMED_ABSENT
    facet = conn.execute(
        "SELECT allergen_peanut, protein_chicken, has_human_verified FROM dish_filter_facets WHERE dish_id='d_curry' AND variant_key='CHICKEN'"
    ).fetchone()
    assert facet["has_human_verified"] == 1
    assert facet["protein_chicken"] == "PRESENT"
    assert facet["allergen_peanut"] == "CONFIRMED_ABSENT"

    # Record per-attribute verification ONLY for protein_chicken
    conn.execute(
        """
        INSERT INTO facet_verification (
            release_id, dish_id, variant_key, attr_key, verified_value, verified_by, verified_at, evidence_ref
        ) VALUES ('rel-v5', 'd_curry', 'CHICKEN', 'protein_chicken', 'PRESENT', 'reviewer-1', ?, 'check-chicken')
        """,
        (now,),
    )
    conn.commit()

    # STRICT mode for peanut MUST NOT let AUTO CONFIRMED_ABSENT through when only protein_chicken is verified!
    assert strict_filter_variants(conn, release_id="rel-v5", allergens=["peanut"]) == []

    # Verifying allergen_peanut with wrong value (CONFIRMED_PRESENT) MUST STILL block STRICT!
    conn.execute(
        """
        INSERT INTO facet_verification (
            release_id, dish_id, variant_key, attr_key, verified_value, verified_by, verified_at, evidence_ref
        ) VALUES ('rel-v5', 'd_curry', 'CHICKEN', 'allergen_peanut', 'CONFIRMED_PRESENT', 'reviewer-1', ?, 'check-peanut-pos')
        """,
        (now,),
    )
    conn.commit()
    assert strict_filter_variants(conn, release_id="rel-v5", allergens=["peanut"]) == []

    # Only verifying allergen_peanut = CONFIRMED_ABSENT for the same release allows STRICT!
    conn.execute(
        """
        UPDATE facet_verification
        SET verified_value = 'CONFIRMED_ABSENT', evidence_ref = 'check-peanut-absent'
        WHERE release_id = 'rel-v5' AND dish_id = 'd_curry' AND variant_key = 'CHICKEN' AND attr_key = 'allergen_peanut'
        """
    )
    conn.commit()
    passed = strict_filter_variants(conn, release_id="rel-v5", allergens=["peanut"])
    assert passed == [{"dish_id": "d_curry", "variant_key": "CHICKEN", "restaurant_id": "r1"}]

    # Verification is scoped strictly to release_id
    assert strict_filter_variants(conn, release_id="rel-other", allergens=["peanut"]) == []
    conn.close()


# ==============================================================================
# P0-D: price_condition defaults to UNKNOWN, CHECK rejects invalid values,
#       pipeline/importer never implicitly write STANDARD, MEMBER_ONLY/UNKNOWN excluded from budget
# ==============================================================================
def test_p0_d_sqlite_v5_default_unknown_check_and_budget_exclusion() -> None:
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"

    for i in range(1, 8):
        conn.execute(
            """
            INSERT INTO dishes (
                dish_id, restaurant_id, area_id, name_original, normalized_name_key,
                dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at
            ) VALUES (?, 'r1', 'sydney_kingsford', ?, ?, 'NOODLES', '面食', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)
            """,
            (f"d{i}", f"Noodle Bowl {i}", f"noodle_{i}", now, now),
        )

    # 1. Omitting price_condition MUST default to 'UNKNOWN' (never 'STANDARD')
    conn.execute(
        """
        INSERT INTO prices (
            price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
            base_price, base_price_cents, price_status, extraction_method, observed_at, created_at
        ) VALUES ('p_default', 'r1', 'd1', 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '5.00', 500, 'VALID', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now),
    )
    default_cond = conn.execute("SELECT price_condition FROM prices WHERE price_id='p_default'").fetchone()[0]
    assert default_cond == "UNKNOWN"

    # 2. CHECK constraint rejects invalid price_condition
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """
            INSERT INTO prices (
                price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
                base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
            ) VALUES ('p_bad', 'r1', 'd1', 'GOOGLE_MAPS', 'DINE_IN', 'BAD', '5.00', 500, 'VALID', 'BOGUS_COND', 'CV_VLM_OCR', ?, ?)
            """,
            (now, now),
        )

    # 3. Insert 5 STANDARD rows ($20.00) + 1 MEMBER_ONLY ($5.00) + 1 UNKNOWN ($5.00)
    for i in range(2, 7):
        conn.execute(
            """
            INSERT INTO prices (
                price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
                base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
            ) VALUES (?, 'r1', ?, 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '20.00', 2000, 'VALID', 'STANDARD', 'CV_VLM_OCR', ?, ?)
            """,
            (f"p_std_{i}", f"d{i}", now, now),
        )
    conn.execute(
        """
        INSERT INTO prices (
            price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
            base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
        ) VALUES ('p_member', 'r1', 'd7', 'GOOGLE_MAPS', 'DINE_IN', 'MEMBER', '5.00', 500, 'VALID', 'MEMBER_ONLY', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now),
    )
    conn.commit()

    # Budget view, restaurant price profiles, and intra-restaurant medians MUST exclude both MEMBER_ONLY ($5) and UNKNOWN ($5)
    budget_ids = {r["price_id"] for r in conn.execute("SELECT price_id FROM v_strict_budget_candidates")}
    assert "p_default" not in budget_ids
    assert "p_member" not in budget_ids
    assert len(budget_ids) == 5

    profiles = compute_restaurant_price_profiles(conn, {})
    assert profiles["r1"]["typical_main_price_dinein"] == "20.00"
    assert profiles["r1"]["price_sample_size_dinein"] == 5

    medians = compute_restaurant_type_medians(conn)
    assert medians[("r1", "NOODLES")] == 2000

    # 4. Running Phase 0 must NEVER overwrite upstream MEMBER_ONLY or non-VALID/unknown-channel rows to STANDARD
    conn.execute(
        """
        INSERT INTO prices (
            price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
            base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
        ) VALUES
            ('p_unpriced', 'r1', 'd7', 'GOOGLE_MAPS', 'DINE_IN', 'UNP', NULL, NULL, 'UNPRICED', 'UNKNOWN', 'CV_VLM_OCR', ?, ?),
            ('p_upstream_mem', 'r1', 'd7', 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '6.00', 600, 'VALID', 'MEMBER_ONLY', 'CV_VLM_OCR', ?, ?),
            ('p_unknown_ch', 'r1', 'd7', 'PARTNER_FEED', 'DINE_IN', 'REGULAR', '6.00', 600, 'VALID', 'UNKNOWN', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now, now, now, now, now),
    )
    conn.commit()
    run_phase0(conn)
    conds = {
        r["price_id"]: r["price_condition"]
        for r in conn.execute("SELECT price_id, price_condition FROM prices WHERE price_id IN ('p_unpriced','p_upstream_mem','p_unknown_ch','p_member')")
    }
    assert conds == {
        "p_unpriced": "UNKNOWN",
        "p_upstream_mem": "MEMBER_ONLY",
        "p_unknown_ch": "UNKNOWN",
        "p_member": "MEMBER_ONLY",
    }
    conn.close()


def test_p0_d_importer_never_implicitly_writes_standard() -> None:
    imp = _load_import_catalog()
    assert imp.normalize_condition(None, "REGULAR", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("", "REGULAR", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("STANDARD", "REGULAR", "UNPRICED") == "UNKNOWN"
    assert imp.normalize_condition("MEMBER_ONLY", "MEMBER", "VALID") == "MEMBER_ONLY"
    assert imp.normalize_condition("UNKNOWN", "REGULAR", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("TIME_WINDOW", "BEFORE_4PM_下午四點之前", "VALID") == "BEFORE_4PM"
    assert imp.normalize_condition("TIME_WINDOW", "AFTER_4PM_下午四點之後", "VALID") == "AFTER_4PM"
    assert imp.normalize_condition("TIME_WINDOW", "LUNCH_SPECIAL", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("STANDARD", "REGULAR", "VALID") == "STANDARD"
    with pytest.raises(ValueError, match="Unsupported price_condition"):
        imp.normalize_condition("VIP_HACK", "REGULAR", "VALID")

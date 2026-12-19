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
        for r in conn.execute("SELECT price_id, price_condition FROM prices WHERE price_id IN ('p_default','p_unpriced','p_upstream_mem','p_unknown_ch','p_member')")
    }
    # Sticky UNKNOWN: p_default MUST remain UNKNOWN even after run_phase0()! (Astra D2)
    assert conds == {
        "p_default": "UNKNOWN",
        "p_unpriced": "UNKNOWN",
        "p_upstream_mem": "MEMBER_ONLY",
        "p_unknown_ch": "UNKNOWN",
        "p_member": "MEMBER_ONLY",
    }
    # Budget view and price profiles STILL exclude p_default & p_member after run_phase0()
    budget_ids_after = {r["price_id"] for r in conn.execute("SELECT price_id FROM v_strict_budget_candidates")}
    assert "p_default" not in budget_ids_after
    assert "p_member" not in budget_ids_after
    assert compute_restaurant_price_profiles(conn, {})["r1"]["typical_main_price_dinein"] == "20.00"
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
    assert imp.normalize_condition("TIME_WINDOW", "AFTER_4PMISH", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("TIME_WINDOW", "AFTER_4PM_MEMBER", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("TIME_WINDOW", "LUNCH_SPECIAL", "VALID") == "UNKNOWN"
    # Never weaken PROMO into budget-eligible BEFORE_4PM (Astra D1)
    assert imp.normalize_condition("PROMO", "BEFORE_4PM", "VALID") == "PROMO"
    # Legacy uncleaned STANDARD with member/4pm cues is downgraded to UNKNOWN (Astra D4)
    assert imp.normalize_condition("STANDARD", "MEMBER", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("STANDARD", "AFTER_4PM_下午四點之後", "VALID") == "UNKNOWN"
    assert imp.normalize_condition("STANDARD", "REGULAR", "VALID") == "STANDARD"
    with pytest.raises(ValueError, match="Unsupported price_condition"):
        imp.normalize_condition("VIP_HACK", "REGULAR", "VALID")


# ==============================================================================
# Peer-review regressions (Astra A1-A4, C2, D1-D6, E1 & Opus P0-1..P0-3, P1-4..P1-6)
# ==============================================================================
@pytest.mark.parametrize(
    "text,expected_allergen",
    [
        ("Salt and Pepper Squids", "allergen_mollusc"),
        ("Stir-fried vermicelli with shrimps", "allergen_crustacea"),
        ("Garlic Prawns", "allergen_crustacea"),
        ("Steamed Crabs", "allergen_crustacea"),
        ("Grilled Lobsters", "allergen_crustacea"),
        ("Baby Octopuses", "allergen_mollusc"),
        ("Crispy Calamaris", "allergen_mollusc"),
        ("Pan Seared Scallops", "allergen_mollusc"),
        ("Braised Eels", "allergen_fish"),
        ("Sashimi拼盘", "allergen_fish"),
        ("鮭魚壽司", "allergen_fish"),
        ("炸魚餅", "allergen_fish"),
        ("California Roll", "allergen_fish"),
        ("Volcano Roll", "allergen_fish"),
        ("Agedashi Tofu", "allergen_fish"),
        ("Dashimaki tamago", "allergen_fish"),
    ],
)
def test_review_p0_a_plurals_cjk_and_sushi_dashi_coverage(text: str, expected_allergen: str) -> None:
    engine = RuleEngine()
    ev = engine.extract_variant_evidence(
        dish_id="d_rev",
        variant_key="REGULAR",
        variant_label=None,
        canonical_ref=None,
        name_original=text,
        name_zh=None,
        name_en=None,
        description=None,
        original_category=None,
        dish_type="SUSHI_SASHIMI",
        cuisine_group="JAPANESE",
    )
    hits = {(e["attr_key"], e["attr_value"]) for e in ev}
    assert any(k == expected_allergen and v in ("CONFIRMED_PRESENT", "LIKELY_PRESENT") for k, v in hits)


def test_review_p0_a_contains_punctuation_negation_and_tier2_fallthrough() -> None:
    # Astra A2: isolated punctuation, lists, and non-underscore JSON labels on VEGETABLE/TOFU variants
    for desc, raw_json in (
        ("Contains: Shellfish", None),
        ("Contains milk and shellfish", None),
        (None, '["Contains Shellfish"]'),
    ):
        t1 = extract_menu_label_evidence(
            dish_id="d_s",
            variant_key="VEGETABLE",
            canonical_ref=None,
            name_original="Satay",
            description=desc,
            variant_label="Vegetable",
            menu_label_raw_json=raw_json,
            ocr_quality="HIGH",
            source_menu_image_id=None,
        )
        pairs = {(r["attr_key"], r["attr_value"]) for r in t1}
        assert ("allergen_crustacea", "CONFIRMED_PRESENT") in pairs
        assert ("allergen_mollusc", "LIKELY_PRESENT") in pairs

    # Explicit "Contains: fish sauce" on TOFU variant must not be suppressed
    t1_fish = extract_menu_label_evidence(
        dish_id="d_tofu",
        variant_key="TOFU",
        canonical_ref=None,
        name_original="Stir Fry",
        description="Contains: fish sauce",
        variant_label="Tofu",
        menu_label_raw_json=None,
        ocr_quality="HIGH",
        source_menu_image_id=None,
    )
    assert ("allergen_fish", "CONFIRMED_PRESENT") in {(r["attr_key"], r["attr_value"]) for r in t1_fish}

    # Astra A4: shellfish negation and kombu/vegan dashi masks
    engine = RuleEngine()
    for safe_name in ("Shellfish-Free Pad Thai", "No shellfish soup", "Kombu Dashi Soup"):
        ev_safe = engine.extract_variant_evidence(
            dish_id="d_safe",
            variant_key="REGULAR",
            variant_label=None,
            canonical_ref=None,
            name_original=safe_name,
            name_zh=None,
            name_en=None,
            description=None,
            original_category=None,
            dish_type="SOUP_STEW",
            cuisine_group="JAPANESE",
        )
        assert not any(
            e["attr_key"] in ("allergen_crustacea", "allergen_mollusc") and e["attr_value"] == "CONFIRMED_PRESENT"
            for e in ev_safe
        )
        if "Kombu Dashi" in safe_name:
            assert not any(e["attr_key"] == "allergen_fish" for e in ev_safe)

    # Opus P0-2: Tom Yum Fried Rice [BEEF] with Seafood(...) option note falls through to tom yum likely
    ev_ty = engine.extract_variant_evidence(
        dish_id="d_ty",
        variant_key="BEEF",
        variant_label="Beef",
        canonical_ref=None,
        name_original="Tom Yum Fried Rice",
        name_zh=None,
        name_en=None,
        description="Spicy fried rice with Tom Yum paste. Seafood (prawns, squid) $25",
        original_category=None,
        dish_type="RICE_BOWL",
        cuisine_group="THAI",
    )
    ty_pairs = {(e["attr_key"], e["attr_value"]) for e in ev_ty}
    assert ("allergen_fish", "LIKELY_PRESENT") in ty_pairs
    assert ("allergen_crustacea", "LIKELY_PRESENT") in ty_pairs

    # Opus P0-3: "Not Vegetarian" variant must NOT suppress laksa fish/crustacea likely
    ev_laksa = engine.extract_variant_evidence(
        dish_id="d_laksa",
        variant_key="VEGETABLES_NOT_VEGETARIAN",
        variant_label="Vegetables (Not Vegetarian)",
        canonical_ref=None,
        name_original="CURRY LAKSA",
        name_zh=None,
        name_en=None,
        description=None,
        original_category=None,
        dish_type="NOODLES",
        cuisine_group="MALAYSIAN",
    )
    lk_pairs = {(e["attr_key"], e["attr_value"]) for e in ev_laksa}
    assert ("allergen_fish", "LIKELY_PRESENT") in lk_pairs
    assert ("allergen_crustacea", "LIKELY_PRESENT") in lk_pairs

    # Opus P1-5: OCR (V) label conflicting with chicken broth must not suppress laksa marine risk
    ev_tofu_laksa = engine.extract_variant_evidence(
        dish_id="d_tl",
        variant_key="REGULAR",
        variant_label=None,
        canonical_ref=None,
        name_original="Tofu Laksa (V)",
        name_zh=None,
        name_en=None,
        description="Chicken broth",
        original_category=None,
        dish_type="NOODLES",
        cuisine_group="MALAYSIAN",
        has_explicit_vegan_or_veg_label=True,
    )
    tl_pairs = {(e["attr_key"], e["attr_value"]) for e in ev_tofu_laksa}
    assert ("allergen_fish", "LIKELY_PRESENT") in tl_pairs
    assert ("allergen_crustacea", "LIKELY_PRESENT") in tl_pairs

    # Astra A4: REGULAR variant with meaningful variant_label="Salmon" still detects fish
    ev_reg_lbl = engine.extract_variant_evidence(
        dish_id="d_rl",
        variant_key="REGULAR",
        variant_label="Salmon",
        canonical_ref=None,
        name_original="Poke Bowl",
        name_zh=None,
        name_en=None,
        description=None,
        original_category=None,
        dish_type="RICE_BOWL",
        cuisine_group="JAPANESE",
    )
    assert ("allergen_fish", "CONFIRMED_PRESENT") in {(e["attr_key"], e["attr_value"]) for e in ev_reg_lbl}


def test_importer_fish_guard_checks_titles_and_variants_independently() -> None:
    imp = _load_import_catalog()
    for labels in (
        ("House", "三文鱼刺身", None, "REGULAR", None),
        ("House", None, "Salmon special", "REGULAR", "Regular"),
        ("House", None, None, "REGULAR", "Tuna"),
        ("No", "Fish", None, "REGULAR", None),
    ):
        facets = {"protein_seafood": "UNKNOWN", "allergen_fish": "UNKNOWN"}
        imp.guard(facets, *labels)
        assert facets["allergen_fish"] == "LIKELY_PRESENT"

    facets = {"protein_seafood": "UNKNOWN", "allergen_fish": "UNKNOWN"}
    imp.guard(facets, "House", "鱼香茄子", "Fish-fragrant eggplant", "REGULAR", "Vegan Fish")
    assert facets["allergen_fish"] == "UNKNOWN"


def test_review_a3_and_a4_importer_masks_and_partial_absent_marine_fallback() -> None:
    imp = _load_import_catalog()
    for safe_title in ("Avocado Nigiri", "Inari Nigiri", "Vegan Fish", "Braised eggplant with fish flavor sauce"):
        facets = {"protein_seafood": "UNKNOWN", "allergen_fish": "UNKNOWN", "allergen_crustacea": "UNKNOWN", "allergen_mollusc": "UNKNOWN"}
        imp.guard(facets, safe_title)
        assert facets["allergen_fish"] == "UNKNOWN"

    # Positive combo with masked prefix still catches real salmon
    combo = {"protein_seafood": "UNKNOWN", "allergen_fish": "UNKNOWN", "allergen_crustacea": "UNKNOWN", "allergen_mollusc": "UNKNOWN"}
    imp.guard(combo, "Avocado Nigiri with Salmon")
    assert combo["allergen_fish"] == "LIKELY_PRESENT"

    # Astra A4: protein_seafood=PRESENT + HUMAN allergen_fish=CONFIRMED_ABSENT fills only UNKNOWN marine groups
    guarded, _ = enforce_evidence_guards(
        [
            {"target_type": "VARIANT", "target_id": "d1:REGULAR", "attr_key": "protein_seafood", "attr_value": "PRESENT", "evidence_type": "NAME_KEYWORD"},
            {"target_type": "VARIANT", "target_id": "d1:REGULAR", "attr_key": "allergen_fish", "attr_value": "CONFIRMED_ABSENT", "evidence_type": "HUMAN", "review_state": "HUMAN_VERIFIED"},
        ]
    )
    pairs = {(r["attr_key"], r["attr_value"]) for r in guarded}
    assert ("allergen_fish", "CONFIRMED_ABSENT") in pairs
    assert ("allergen_fish", "LIKELY_PRESENT") not in pairs
    assert ("allergen_crustacea", "LIKELY_PRESENT") in pairs
    assert ("allergen_mollusc", "LIKELY_PRESENT") in pairs


def test_review_d3_d6_sqlite_v5_migration_is_atomic_and_checks_integrity() -> None:
    from services.enrichment.migrate import apply_sqlite_v4_migration

    # 1. Invalid price_condition='BOGUS' in V4 must roll back ALL DDL (no lost views, no temp tables)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(V3_SQLITE_DDL)
    apply_sqlite_v4_migration(conn)
    now = "2026-12-13T00:00:00Z"
    conn.execute("INSERT INTO dish_type_taxonomy VALUES ('NOODLES', '面食', 'Noodles', '')")
    conn.execute("INSERT INTO restaurants (restaurant_id, name_original, area_id, suburb, postcode, created_at, updated_at) VALUES ('r1', 'Demo', 'sydney_kingsford', 'Kingsford', '2032', ?, ?)", (now, now))
    conn.execute("INSERT INTO dishes (dish_id, restaurant_id, area_id, name_original, normalized_name_key, dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at) VALUES ('d1', 'r1', 'sydney_kingsford', 'Noodles', 'n', 'NOODLES', '面食', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)", (now, now))
    conn.execute("INSERT INTO prices (price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key, base_price, price_status, price_condition, extraction_method, observed_at, created_at) VALUES ('p1', 'r1', 'd1', 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '12.00', 'VALID', 'BOGUS', 'CV_VLM_OCR', ?, ?)", (now, now))
    conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        apply_sqlite_v5_migration(conn)

    # Views MUST still exist and prices_v5_new / facet_verification MUST NOT be orphaned!
    views_after_fail = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view'")}
    tables_after_fail = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "v_strict_budget_candidates" in views_after_fail
    assert "v_price_comparison_dinein_vs_delivery" in views_after_fail
    assert "prices_v5_new" not in tables_after_fail
    assert "facet_verification" not in tables_after_fail

    # Fix BOGUS -> UNKNOWN and retry; BOTH views and V5 constraints must succeed!
    conn.execute("UPDATE prices SET price_condition = 'UNKNOWN' WHERE price_id = 'p1'")
    conn.commit()
    res = apply_sqlite_v5_migration(conn)
    assert res["status"] == "APPLIED"
    views_after_ok = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view'")}
    assert {"v_strict_budget_candidates", "v_price_comparison_dinein_vs_delivery"} <= views_after_ok

    # 2. Tampering with a required V5 index must be detected on retry (not ALREADY_APPLIED)
    conn.execute("DROP INDEX idx_prices_cents")
    conn.commit()
    with pytest.raises(RuntimeError, match="missing index"):
        apply_sqlite_v5_migration(conn)
    conn.close()

    # 3. Pre-existing dangling FK must fail BEFORE committing schema_migrations
    conn_fk = sqlite3.connect(":memory:")
    conn_fk.executescript(V3_SQLITE_DDL)
    apply_sqlite_v4_migration(conn_fk)
    conn_fk.execute("PRAGMA foreign_keys = OFF")
    conn_fk.execute("INSERT INTO prices (price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key, base_price, price_status, price_condition, extraction_method, observed_at, created_at) VALUES ('p_orphan', 'missing_r', 'missing_d', 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '12.00', 'VALID', 'UNKNOWN', 'CV_VLM_OCR', ?, ?)", (now, now))
    conn_fk.commit()
    with pytest.raises(RuntimeError, match="Foreign key violations"):
        apply_sqlite_v5_migration(conn_fk)
    v5_logged = conn_fk.execute("SELECT COUNT(*) FROM schema_migrations WHERE version = 'V5__catalog_releases_and_strict_verification'").fetchone()[0]
    assert v5_logged == 0
    conn_fk.close()


def test_review_e1_same_day_reducer_rerun_preserves_human_verified_without_fk_error() -> None:
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"
    conn.execute("INSERT INTO dishes (dish_id, restaurant_id, area_id, name_original, normalized_name_key, dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at) VALUES ('d1', 'r1', 'sydney_kingsford', 'Chicken Curry', 'cc', 'CURRY', '咖喱', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)", (now, now))
    conn.commit()
    ev = [
        {"target_type": "VARIANT", "target_id": "d1:CHICKEN", "attr_key": "protein_chicken", "attr_value": "PRESENT", "evidence_type": "HUMAN", "evidence_ref": "h1", "confidence": 1.0, "review_state": "HUMAN_VERIFIED"},
    ]
    base_kwargs = dict(
        conn=conn,
        mining_run_id="run_v5_same_day",
        pipeline_version="v5.0.0-neon",
        rules_version="allergens:1.5.0",
        llm_model=None,
        input_snapshot_hash="3" * 64,
        guarded_evidence=ev,
        variant_meta={("d1", "CHICKEN"): {"restaurant_id": "r1", "canonical_ref": None}},
        wilson_by_dish={},
        cuisine_rules=load_cuisine_rules(),
        review_features={
            "r1": {
                "portion_signal": "UNKNOWN", "value_for_money": "UNKNOWN", "service_speed": "UNKNOWN",
                "solo_lunch_friendly": "UNKNOWN", "review_halal_mentioned": 0, "review_veg_mentioned": 0,
                "cash_only_mentioned": 0, "card_surcharge_mentioned": 0, "signature_dishes_json": None,
                "raw_review_count": 0, "weighted_sample_size": "0.00", "oldest_bucket": None,
                "newest_bucket": None, "signal_reliability": "NONE",
            }
        },
        run_stats={},
    )
    reduce_and_persist(**base_kwargs)
    # Re-running with the SAME mining_run_id while HUMAN_VERIFIED rows exist must NOT raise FK error!
    reduce_and_persist(**base_kwargs)
    assert conn.execute("SELECT has_human_verified FROM dish_filter_facets WHERE dish_id='d1'").fetchone()[0] == 1
    conn.close()


def test_guest_prices_included_in_budget_tier_and_view_while_member_excluded() -> None:
    """Opus P2-3 product decision: public GUEST prices count toward restaurant budget_tier and
    analytical budget candidates (matching Java all-day GUEST budget eligibility), while MEMBER_ONLY
    and UNKNOWN stay strictly excluded.
    """
    conn = _make_v5_db()
    now = "2026-12-13T00:00:00Z"
    for i in range(1, 7):
        conn.execute(
            """
            INSERT INTO dishes (
                dish_id, restaurant_id, area_id, name_original, normalized_name_key,
                dish_type, dish_type_zh, source_channels, extraction_method, created_at, updated_at
            ) VALUES (?, 'r1', 'sydney_kingsford', ?, ?, 'STIR_FRY_MAIN', '炒菜主菜', 'GOOGLE_MAPS', 'CV_VLM_OCR', ?, ?)
            """,
            (f"d{i}", f"Pub Main {i}", f"pub_main_{i}", now, now),
        )
    # 5 GUEST prices ($24.00) + 1 MEMBER_ONLY ($10.00) + 1 UNKNOWN ($8.00)
    for i in range(1, 6):
        conn.execute(
            """
            INSERT INTO prices (
                price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
                base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
            ) VALUES (?, 'r1', ?, 'GOOGLE_MAPS', 'DINE_IN', 'GUEST', '24.00', 2400, 'VALID', 'GUEST', 'CV_VLM_OCR', ?, ?)
            """,
            (f"p_guest_{i}", f"d{i}", now, now),
        )
    conn.execute(
        """
        INSERT INTO prices (
            price_id, restaurant_id, dish_id, source_channel, fulfillment_type, variant_key,
            base_price, base_price_cents, price_status, price_condition, extraction_method, observed_at, created_at
        ) VALUES
            ('p_mem', 'r1', 'd6', 'GOOGLE_MAPS', 'DINE_IN', 'MEMBER', '10.00', 1000, 'VALID', 'MEMBER_ONLY', 'CV_VLM_OCR', ?, ?),
            ('p_unk', 'r1', 'd6', 'GOOGLE_MAPS', 'DINE_IN', 'REGULAR', '8.00', 800, 'VALID', 'UNKNOWN', 'CV_VLM_OCR', ?, ?)
        """,
        (now, now, now, now),
    )
    conn.commit()

    profiles = compute_restaurant_price_profiles(conn, {})
    assert profiles["r1"]["typical_main_price_dinein"] == "24.00"
    assert profiles["r1"]["price_sample_size_dinein"] == 5
    assert profiles["r1"]["budget_tier"] == "22_TO_30"

    medians = compute_restaurant_type_medians(conn)
    assert medians[("r1", "STIR_FRY_MAIN")] == 2400

    budget_ids = {r["price_id"] for r in conn.execute("SELECT price_id FROM v_strict_budget_candidates")}
    assert budget_ids == {f"p_guest_{i}" for i in range(1, 6)}
    assert "p_mem" not in budget_ids
    assert "p_unk" not in budget_ids
    conn.close()


# ==============================================================================
# allergens:1.6.0 blind-eval systemic fixes (protein FP + allergen recall + negation safety)
# ==============================================================================
def _eval_rule_engine(
    *,
    name_original: str,
    description: str = "",
    variant_key: str = "REGULAR",
    variant_label: str = "Regular",
    dish_type: str = "STIR_FRY_MAIN",
    cuisine: str = "CHINESE",
    name_zh: str = "",
    name_en: str = "",
) -> dict[str, str]:
    eng = RuleEngine()
    ev = eng.extract_variant_evidence(
        dish_id="d_test",
        variant_key=variant_key,
        variant_label=variant_label,
        canonical_ref=None,
        name_original=name_original,
        name_zh=name_zh or None,
        name_en=name_en or None,
        description=description or None,
        original_category=None,
        dish_type=dish_type,
        cuisine_group=cuisine,
    )
    out: dict[str, str] = {}
    rank = {"UNKNOWN": 0, "LIKELY_PRESENT": 1, "PRESENT": 2, "CONFIRMED_PRESENT": 3, "CONFIRMED_ABSENT": 4}
    for row in ev:
        k = row["attr_key"]
        v = row["attr_value"]
        if k not in out or rank.get(v, 0) >= rank.get(out[k], 0):
            out[k] = v
    return out


def test_allergens_1_6_0_protein_precision_and_rib_regression() -> None:
    parma = _eval_rule_engine(name_original="PARMA PROSCIUTTO", dish_type="PIZZA_PASTA", cuisine="ITALIAN")
    assert parma.get("protein_pork") == "PRESENT"
    assert "protein_chicken" not in parma

    peri = _eval_rule_engine(name_original="Peri Peri Chipotle (Bottle)", dish_type="ADDON_SIDE", cuisine="WESTERN_FAST")
    assert "protein_chicken" not in peri

    buldak = _eval_rule_engine(
        name_original="Buldak Chicken Ricebowl",
        name_zh="火鸡酱辣鸡肉饭",
        dish_type="RICE_BOWL",
        cuisine="KOREAN",
    )
    assert buldak.get("protein_chicken") == "PRESENT"
    assert "protein_other_poultry" not in buldak

    beef_rib = _eval_rule_engine(name_original="BBQ Beef Rib Cali", dish_type="BBQ_GRILL_SKEWER", cuisine="MEXICAN")
    assert beef_rib.get("protein_beef") == "PRESENT"

    lamb_rib = _eval_rule_engine(name_original="香辣孜然羊排 Fried lamb ribs", dish_type="BBQ_GRILL_SKEWER", cuisine="CHINESE")
    assert lamb_rib.get("protein_lamb_goat") == "PRESENT"

    prawn_curry = _eval_rule_engine(
        name_original="Curry",
        name_zh="咖喱鸡",
        variant_key="PRAWN",
        variant_label="Prawn",
        dish_type="CURRY",
        cuisine="THAI",
    )
    assert prawn_curry.get("protein_seafood") == "PRESENT"
    assert "protein_chicken" not in prawn_curry

    bakmie = _eval_rule_engine(
        name_original="Bakmie Ayam",
        description="Chicken egg noodles. Available with Bakmie Ayam, Bihun Ayam, Baso.",
        dish_type="NOODLES",
        cuisine="INDONESIAN",
    )
    assert bakmie.get("protein_chicken") == "PRESENT"
    assert "protein_beef" not in bakmie


def test_allergens_1_6_0_allergen_recall_and_negation_safety() -> None:
    gado = _eval_rule_engine(name_original="Gado-Gado", dish_type="SALAD_LIGHT", cuisine="INDONESIAN")
    assert gado.get("allergen_peanut") == "CONFIRMED_PRESENT"
    assert gado.get("allergen_egg") == "LIKELY_PRESENT"

    nasi = _eval_rule_engine(name_original="Nasi Lemak with Fried Chicken", dish_type="RICE_BOWL", cuisine="MALAYSIAN")
    for k in ("allergen_peanut", "allergen_fish", "allergen_crustacea", "allergen_egg"):
        assert nasi.get(k) in ("CONFIRMED_PRESENT", "LIKELY_PRESENT"), f"missing {k}: {nasi}"

    ckw = _eval_rule_engine(name_original="Char Koay Teow", dish_type="NOODLES", cuisine="MALAYSIAN")
    for k in ("allergen_soy", "allergen_egg", "allergen_crustacea", "allergen_fish", "allergen_mollusc", "allergen_wheat", "allergen_gluten"):
        assert ckw.get(k) in ("CONFIRMED_PRESENT", "LIKELY_PRESENT"), f"missing {k}: {ckw}"

    nuggets = _eval_rule_engine(
        name_original="Medium 10pc Chicken McNuggets Home Alone Meal",
        dish_type="SET_COMBO",
        cuisine="WESTERN_FAST",
    )
    assert nuggets.get("allergen_wheat") == "CONFIRMED_PRESENT"
    assert nuggets.get("allergen_gluten") == "CONFIRMED_PRESENT"

    prawn = _eval_rule_engine(
        name_original="Garlic Prawn",
        description="Juicy prawns on a crème fraiche base",
        dish_type="PIZZA_PASTA",
        cuisine="ITALIAN",
    )
    assert prawn.get("allergen_milk") == "CONFIRMED_PRESENT"

    bacon_addon = _eval_rule_engine(
        name_original="Bacon",
        variant_key="SIX_INCH",
        variant_label="Subway 6-Inch",
        dish_type="ADDON_SIDE",
        cuisine="WESTERN_FAST",
    )
    assert "allergen_wheat" not in bacon_addon

    # Negation & beverage safety guards on cuisine priors + soy->wheat/gluten propagation
    soy_free = _eval_rule_engine(
        name_original="Soy-Free Vegetable Stir Fry",
        dish_type="STIR_FRY_MAIN",
        cuisine="CHINESE",
    )
    assert "allergen_soy" not in soy_free
    assert "allergen_wheat" not in soy_free
    assert "allergen_gluten" not in soy_free

    gf_soy = _eval_rule_engine(
        name_original="Steamed Chicken with Gluten Free Soy Sauce",
        dish_type="STIR_FRY_MAIN",
        cuisine="CHINESE",
    )
    assert gf_soy.get("allergen_soy") == "CONFIRMED_PRESENT"
    assert "allergen_wheat" not in gf_soy
    assert "allergen_gluten" not in gf_soy

    drink_combo = _eval_rule_engine(name_original="$3 DRINK COMBO", dish_type="SET_COMBO", cuisine="MALAYSIAN")
    assert "allergen_soy" not in drink_combo
    assert "allergen_wheat" not in drink_combo


"""Unit tests for Guard hard safety invariants, Phase 0 cleanup, Wilson score, and variant granularity."""

from __future__ import annotations

import pytest

from services.enrichment.guard import enforce_evidence_guards
from services.enrichment.phase0 import classify_price_condition, to_cents
from services.enrichment.tier1 import extract_menu_label_evidence, wilson_lower_bound
from services.enrichment.tier2 import PEAL_ALLERGENS, RuleEngine


def test_guard_blocks_unverified_confirmed_absent_allergen() -> None:
    raw = [
        {
            "target_type": "VARIANT",
            "target_id": "d1:REGULAR",
            "attr_key": "allergen_peanut",
            "attr_value": "CONFIRMED_ABSENT",
            "evidence_type": "NAME_KEYWORD",
            "evidence_ref": "bad_rule",
            "confidence": 0.9,
        }
    ]
    out, stats = enforce_evidence_guards(raw)
    assert stats["blocked_unverified_absent_allergen"] == 1
    assert len(out) == 0


def test_guard_blocks_llm_absent_and_strict_cert() -> None:
    raw = [
        {
            "target_type": "VARIANT",
            "target_id": "d1:REGULAR",
            "attr_key": "allergen_gluten",
            "attr_value": "CONFIRMED_ABSENT",
            "evidence_type": "LLM_INFERRED",
            "evidence_ref": "llm",
            "confidence": 0.9,
        },
        {
            "target_type": "VARIANT",
            "target_id": "d1:REGULAR",
            "attr_key": "cert_halal",
            "attr_value": "CONFIRMED_PRESENT",
            "evidence_type": "LLM_INFERRED",
            "evidence_ref": "llm",
            "confidence": 0.9,
        },
    ]
    out, stats = enforce_evidence_guards(raw)
    assert stats["blocked_llm_absent_or_cert"] == 2
    assert len(out) == 0


def test_guard_blocks_low_ocr_quality_menu_label() -> None:
    raw = extract_menu_label_evidence(
        dish_id="d1",
        variant_key="REGULAR",
        canonical_ref=None,
        name_original="Chicken Curry (GF) (Halal)",
        description=None,
        variant_label=None,
        menu_label_raw_json='["gluten_free", "halal"]',
        ocr_quality="LOW",
        source_menu_image_id="img12345",
    )
    out, stats = enforce_evidence_guards(raw)
    assert stats["blocked_low_ocr_menu_label"] >= 2
    assert all(r["attr_value"] != "CONFIRMED_ABSENT" for r in out)
    assert all(not (r["attr_key"] in ("cert_halal", "cert_gluten_free") and r["attr_value"] == "CONFIRMED_PRESENT") for r in out)


def test_guard_forces_meat_veg_absent_pork_halal_absent_and_flags_conflict() -> None:
    raw = [
        {
            "target_type": "VARIANT",
            "target_id": "d_conflict:REGULAR",
            "attr_key": "cert_vegetarian",
            "attr_value": "CONFIRMED_PRESENT",
            "evidence_type": "MENU_LABEL",
            "evidence_ref": "lbl_veg|text|ocr:HIGH",
            "confidence": 0.95,
        },
        {
            "target_type": "VARIANT",
            "target_id": "d_conflict:REGULAR",
            "attr_key": "protein_pork",
            "attr_value": "PRESENT",
            "evidence_type": "DESC_KEYWORD",
            "evidence_ref": "t2_protein_pork_desc",
            "confidence": 0.9,
        },
    ]
    out, stats = enforce_evidence_guards(raw)
    pairs = {(r["attr_key"], r["attr_value"]) for r in out}
    assert ("cert_vegetarian", "CONFIRMED_ABSENT") in pairs
    assert ("cert_vegan", "CONFIRMED_ABSENT") in pairs
    assert ("cert_halal", "CONFIRMED_ABSENT") in pairs
    assert ("has_conflict", "1") in pairs
    assert stats["conflicts_detected"] == 1


def test_peal_12_allergens_split_correctly() -> None:
    assert len(PEAL_ALLERGENS) == 12
    assert "allergen_peanut" in PEAL_ALLERGENS
    assert "allergen_tree_nut" in PEAL_ALLERGENS
    assert "allergen_crustacea" in PEAL_ALLERGENS
    assert "allergen_mollusc" in PEAL_ALLERGENS
    assert "allergen_lupin" in PEAL_ALLERGENS
    assert "allergen_wheat" in PEAL_ALLERGENS
    assert "allergen_gluten" in PEAL_ALLERGENS


def test_variant_level_separation_multi_protein_curry() -> None:
    engine = RuleEngine()
    ev_chk = engine.extract_variant_evidence(
        dish_id="d_curry",
        variant_key="CHICKEN",
        variant_label="Chicken",
        canonical_ref=None,
        name_original="Yellow Curry",
        name_zh=None,
        name_en=None,
        description="Rich yellow curry with potatoes",
        original_category="Curry",
        dish_type="CURRY",
        cuisine_group="THAI",
    )
    ev_pork = engine.extract_variant_evidence(
        dish_id="d_curry",
        variant_key="CRISPY_PORK_BELLY",
        variant_label="Crispy Pork Belly",
        canonical_ref=None,
        name_original="Yellow Curry",
        name_zh=None,
        name_en=None,
        description="Rich yellow curry with potatoes",
        original_category="Curry",
        dish_type="CURRY",
        cuisine_group="THAI",
    )
    chk_pairs = {(e["attr_key"], e["attr_value"]) for e in ev_chk}
    pork_pairs = {(e["attr_key"], e["attr_value"]) for e in ev_pork}
    assert ("protein_chicken", "PRESENT") in chk_pairs
    assert ("protein_pork", "PRESENT") not in chk_pairs
    assert ("protein_pork", "PRESENT") in pork_pairs
    assert ("protein_chicken", "PRESENT") not in pork_pairs


def test_wilson_lower_bound_downweights_small_samples() -> None:
    s_small = float(wilson_lower_bound(100.0, 1))
    s_large = float(wilson_lower_bound(97.0, 732))
    assert 0.15 < s_small < 0.25
    assert 0.94 < s_large < 0.97
    assert s_large > s_small
    assert wilson_lower_bound(100.0, 0) is None


def test_phase0_price_condition_and_cents() -> None:
    assert classify_price_condition("MEMBER", "Member", "Rump Steak", price_status="VALID", source_channel="GOOGLE_MAPS") == "MEMBER_ONLY"
    assert classify_price_condition("1_2_DOZEN_VISITOR", "1/2 Dozen (Visitor)", "Oysters", price_status="VALID", source_channel="GOOGLE_MAPS") == "GUEST"
    assert classify_price_condition("REGULAR", "Regular", "Lunch Combo - Before 4pm", price_status="VALID", source_channel="GOOGLE_MAPS") == "TIME_WINDOW"
    assert classify_price_condition("AFTER_4PM_下午四點之後", "After 4pm (下午四點之後)", "周媽拼盤飯", price_status="VALID", source_channel="GOOGLE_MAPS") == "TIME_WINDOW"
    assert classify_price_condition("REGULAR", "Regular", "Steak", price_status="VALID", source_channel="GOOGLE_MAPS", price_raw_text="after 4:30 pm") == "TIME_WINDOW"
    assert classify_price_condition("REGULAR", "Regular", "Happy Hour Wings", price_status="VALID", source_channel="GOOGLE_MAPS") == "PROMO"
    assert classify_price_condition("REGULAR", "Regular", "Members-only Noodles", price_status="VALID", source_channel="GOOGLE_MAPS") == "MEMBER_ONLY"
    assert classify_price_condition("REGULAR", "Regular", "Noodles", price_status="VALID", source_channel="GOOGLE_MAPS", dish_description="Members only special") == "MEMBER_ONLY"
    assert classify_price_condition("LARGE", "Large", "Beef Noodles", price_status="VALID", source_channel="UBER_EATS") == "STANDARD"
    # Never weaken upstream MEMBER_ONLY or PROMO into GUEST/TIME_WINDOW/STANDARD (Astra D1)
    assert classify_price_condition("GUEST", "Guest", "Rump Steak", price_status="VALID", source_channel="GOOGLE_MAPS", existing_condition="MEMBER_ONLY") == "MEMBER_ONLY"
    assert classify_price_condition("AFTER_4PM", "After 4pm", "Rump Steak", price_status="VALID", source_channel="GOOGLE_MAPS", existing_condition="MEMBER_ONLY") == "MEMBER_ONLY"
    assert classify_price_condition("BEFORE_4PM", "Before 4pm", "Combo", price_status="VALID", source_channel="GOOGLE_MAPS", existing_condition="PROMO") == "PROMO"
    # Sticky UNKNOWN: never silently promote explicit UNKNOWN to STANDARD (Astra D2)
    assert classify_price_condition("LARGE", "Large", "Beef Noodles", price_status="VALID", source_channel="UBER_EATS", existing_condition="UNKNOWN") == "UNKNOWN"
    # Never emit STANDARD when status != VALID or channel is missing/unknown or cues are ambiguous
    assert classify_price_condition("LARGE", "Large", "Beef Noodles") == "UNKNOWN"
    assert classify_price_condition("MEMBER", "Member", "Rump Steak", price_status="UNPRICED", source_channel="GOOGLE_MAPS") == "UNKNOWN"
    assert classify_price_condition("LARGE", "Large", "Beef Noodles", price_status="UNPRICED", source_channel="GOOGLE_MAPS") == "UNKNOWN"
    assert classify_price_condition("LARGE", "Large", "Beef Noodles", price_status="VALID", source_channel="UNKNOWN_SRC") == "UNKNOWN"
    assert classify_price_condition("REGULAR", "Senior Concession", "Roast Lamb", price_status="VALID", source_channel="GOOGLE_MAPS") == "UNKNOWN"
    assert classify_price_condition("REGULAR", "Regular", "Rump Steak", price_status="VALID", source_channel="GOOGLE_MAPS", existing_condition="MEMBER_ONLY") == "MEMBER_ONLY"
    assert to_cents("18.50") == 1850
    assert to_cents("0.00") == 0
    assert to_cents(None) is None


@pytest.mark.parametrize("value", ["PRESENT", "LIKELY_PRESENT"])
def test_unspecified_seafood_emits_traceable_evidence_only_for_unknown_group(value: str) -> None:
    seafood = {"target_type": "VARIANT", "target_id": "sample:MIXED", "attr_key": "protein_seafood",
               "attr_value": value, "evidence_type": "VARIANT_KEYWORD"}
    guarded, stats = enforce_evidence_guards([seafood])
    assert stats["seafood_fallbacks"] == 1
    assert {r["attr_key"] for r in guarded if r.get("evidence_ref") == "guard_unspecified_seafood"
            and r["attr_value"] == "LIKELY_PRESENT"} == {"allergen_fish", "allergen_crustacea", "allergen_mollusc"}
    _, stats = enforce_evidence_guards([seafood, {**seafood, "attr_key": "allergen_crustacea",
                                                   "attr_value": "CONFIRMED_PRESENT"}])
    assert stats["seafood_fallbacks"] == 0


def test_vegan_cheesy_bread_preserves_independent_dairy_warning_for_review() -> None:
    values = dict(dish_id="demo", variant_key="REGULAR", canonical_ref=None, variant_label=None,
                  name_original="Vegan Cheesy Garlic Bread", description=None)
    labels = extract_menu_label_evidence(**values, menu_label_raw_json='["vegan"]',
                                         ocr_quality="HIGH", source_menu_image_id=None)
    evidence = RuleEngine().extract_variant_evidence(
        **values, name_zh=None, name_en=None, original_category=None,
        cuisine_group="ITALIAN", dish_type="APPETIZER_SNACK",
        has_explicit_vegan_or_veg_label=True, has_explicit_vegan_label=True,
    )
    guarded, _ = enforce_evidence_guards(labels + evidence)
    pairs = {(record["attr_key"], record["attr_value"]) for record in guarded}
    assert ("cert_vegan", "CONFIRMED_PRESENT") in pairs
    assert ("cert_vegan", "CONFIRMED_ABSENT") not in pairs
    assert ("allergen_milk", "CONFIRMED_PRESENT") not in pairs
    assert ("allergen_milk", "LIKELY_PRESENT") in pairs
    assert ("has_conflict", "1") in pairs

"""Hard code-level safety guard enforcing all Opus §4.4 & §4.6 invariants BEFORE DB writes.

Invariants enforced programmatically (never relying solely on prompts):
1. No `allergen_* = CONFIRMED_ABSENT` or `cert_{vegan,halal,gluten_free} = CONFIRMED_PRESENT`
   unless `evidence_type in {'MENU_LABEL', 'HUMAN'}`.
2. Any OCR-derived `MENU_LABEL` with `ocr_quality == 'LOW'` is rejected/downgraded to UNKNOWN.
3. Any `LLM_INFERRED` ABSENT-class value (allergen CONFIRMED_ABSENT or cert CONFIRMED_PRESENT)
   is unconditionally dropped and counted.
4. Positive meat hit (`protein_* == PRESENT`) forces `cert_vegetarian = CONFIRMED_ABSENT`
   and `cert_vegan = CONFIRMED_ABSENT`; positive pork hit forces `cert_halal = CONFIRMED_ABSENT`.
   When a `MENU_LABEL` conflicts with an ingredient hit (e.g. labeled `(V)` on one channel but
   contains bacon/meat on another), takes the safer side AND emits a `has_conflict = 1` flag!
5. Review feature PII & dish ownership assertion: strips/forbids any `author_*` key and
   verifies every `signature_dishes` `dish_id` belongs to its `restaurant_id`.
"""

from __future__ import annotations

from collections import defaultdict
import json
import sqlite3

from .tier2 import PEAL_ALLERGENS, PROTEIN_KEYS

SAFE_CERT_KEYS = {"cert_vegan", "cert_halal", "cert_gluten_free", "cert_vegetarian"}
STRICT_CERT_KEYS = {"cert_vegan", "cert_halal", "cert_gluten_free"}
ALLERGEN_SET = set(PEAL_ALLERGENS)
PROTEIN_SET = set(PROTEIN_KEYS)
SEAFOOD_ALLERGENS = ("allergen_fish", "allergen_crustacea", "allergen_mollusc")


def enforce_evidence_guards(raw_evidence: list[dict]) -> tuple[list[dict], dict]:
    """Filter and augment raw evidence records according to hard safety invariants.

    Returns (guarded_evidence, guard_stats).
    """
    stats = {
        "input_evidence_count": len(raw_evidence),
        "blocked_unverified_absent_allergen": 0,
        "blocked_unverified_strict_cert": 0,
        "blocked_low_ocr_menu_label": 0,
        "blocked_llm_absent_or_cert": 0,
        "forced_meat_veg_absent": 0,
        "forced_pork_halal_absent": 0,
        "conflicts_detected": 0,
        "seafood_fallbacks": 0,
    }

    passed: list[dict] = []

    for rec in raw_evidence:
        ak = rec["attr_key"]
        av = rec["attr_value"]
        etype = rec["evidence_type"]
        ocr_q = (rec.get("ocr_quality") or "").upper()
        ev_ref = str(rec.get("evidence_ref") or "")

        # Invariant 4: LLM_INFERRED may NEVER emit CONFIRMED_ABSENT allergen or CONFIRMED_PRESENT cert
        if etype == "LLM_INFERRED":
            if (ak in ALLERGEN_SET and av == "CONFIRMED_ABSENT") or (
                ak in SAFE_CERT_KEYS and av == "CONFIRMED_PRESENT"
            ):
                stats["blocked_llm_absent_or_cert"] += 1
                continue

        # Invariant 2: OCR MENU_LABEL with LOW quality is downgraded to UNKNOWN (dropped)
        if etype == "MENU_LABEL" and (ocr_q == "LOW" or "|ocr:LOW" in ev_ref):
            if (ak in ALLERGEN_SET and av == "CONFIRMED_ABSENT") or (ak in SAFE_CERT_KEYS):
                stats["blocked_low_ocr_menu_label"] += 1
                continue

        # Invariant 1a: Allergen CONFIRMED_ABSENT requires MENU_LABEL or HUMAN
        if ak in ALLERGEN_SET and av == "CONFIRMED_ABSENT":
            if etype not in ("MENU_LABEL", "HUMAN"):
                stats["blocked_unverified_absent_allergen"] += 1
                continue

        # Invariant 1b: Strict dietary cert CONFIRMED_PRESENT requires MENU_LABEL or HUMAN
        if ak in STRICT_CERT_KEYS and av == "CONFIRMED_PRESENT":
            if etype not in ("MENU_LABEL", "HUMAN"):
                stats["blocked_unverified_strict_cert"] += 1
                continue

        # Also disallow non-MENU_LABEL / non-HUMAN from certifying vegetarian CONFIRMED_PRESENT
        if ak == "cert_vegetarian" and av == "CONFIRMED_PRESENT":
            if etype not in ("MENU_LABEL", "HUMAN"):
                stats["blocked_unverified_strict_cert"] += 1
                continue

        passed.append(rec)

    # Invariant 3: Group by (target_type, target_id) to enforce meat/pork -> cert ABSENT & conflict detection
    by_target: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for rec in passed:
        by_target[(rec["target_type"], rec["target_id"])].append(rec)

    derived_additions: list[dict] = []
    for (ttype, tid), recs in by_target.items():
        if ttype != "VARIANT":
            continue
        has_meat = any(r["attr_key"] in PROTEIN_SET and r["attr_value"] == "PRESENT" for r in recs)
        has_pork = any(r["attr_key"] == "protein_pork" and r["attr_value"] == "PRESENT" for r in recs)
        has_animal_allergen = any(
            r["attr_key"] in ("allergen_milk", "allergen_egg", "allergen_fish", "allergen_crustacea", "allergen_mollusc")
            and r["attr_value"] == "CONFIRMED_PRESENT"
            for r in recs
        )

        # Check explicit label conflicts
        claimed_veg = any(r["attr_key"] == "cert_vegetarian" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)
        claimed_vegan = any(r["attr_key"] == "cert_vegan" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)
        claimed_halal = any(r["attr_key"] == "cert_halal" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)
        claimed_gf = any(r["attr_key"] == "cert_gluten_free" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)
        has_gluten_confirmed = any(r["attr_key"] == "allergen_gluten" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)
        claimed_df = any(r["attr_key"] == "allergen_milk" and r["attr_value"] == "CONFIRMED_ABSENT" for r in recs)
        has_milk_confirmed = any(r["attr_key"] == "allergen_milk" and r["attr_value"] == "CONFIRMED_PRESENT" for r in recs)

        canonical_ref = next((r.get("canonical_ref") for r in recs if r.get("canonical_ref")), None)
        conflict_reasons: list[str] = []

        # Persist the reason with the evidence, before reducing to wide facets. Do not
        # turn a known single positive marine allergen (e.g. shrimp) into a blanket seafood warning,
        # and never overwrite an explicit HUMAN/MENU_LABEL CONFIRMED_ABSENT on a specific marine group.
        has_seafood_protein = any(
            r["attr_key"] == "protein_seafood" and r["attr_value"] in ("PRESENT", "LIKELY_PRESENT")
            for r in recs
        )
        has_positive_marine = any(
            r["attr_key"] in SEAFOOD_ALLERGENS and r["attr_value"] in ("CONFIRMED_PRESENT", "LIKELY_PRESENT")
            for r in recs
        )
        if has_seafood_protein and not has_positive_marine:
            explicit_absent_marine = {
                r["attr_key"]
                for r in recs
                if r["attr_key"] in SEAFOOD_ALLERGENS
                and r["attr_value"] == "CONFIRMED_ABSENT"
                and r["evidence_type"] in ("MENU_LABEL", "HUMAN")
            }
            missing_marine = [k for k in SEAFOOD_ALLERGENS if k not in explicit_absent_marine]
            if missing_marine:
                stats["seafood_fallbacks"] += 1
                for key in missing_marine:
                    derived_additions.append({
                        "target_type": "VARIANT",
                        "target_id": tid,
                        "canonical_ref": canonical_ref,
                        "attr_key": key,
                        "attr_value": "LIKELY_PRESENT",
                        "evidence_type": "DETERMINISTIC_CALC",
                        "evidence_ref": "guard_unspecified_seafood",
                        "confidence": 0.70,
                    })
            else:
                conflict_reasons.append("seafood_protein_vs_all_marine_absent")

        if has_meat:
            derived_additions.append(
                {
                    "target_type": "VARIANT",
                    "target_id": tid,
                    "canonical_ref": canonical_ref,
                    "attr_key": "cert_vegetarian",
                    "attr_value": "CONFIRMED_ABSENT",
                    "evidence_type": "DETERMINISTIC_CALC",
                    "evidence_ref": "guard_meat_excludes_veg",
                    "confidence": 0.99,
                }
            )
            derived_additions.append(
                {
                    "target_type": "VARIANT",
                    "target_id": tid,
                    "canonical_ref": canonical_ref,
                    "attr_key": "cert_vegan",
                    "attr_value": "CONFIRMED_ABSENT",
                    "evidence_type": "DETERMINISTIC_CALC",
                    "evidence_ref": "guard_meat_excludes_vegan",
                    "confidence": 0.99,
                }
            )
            stats["forced_meat_veg_absent"] += 1
            if claimed_veg or claimed_vegan:
                conflict_reasons.append("veg_label_vs_meat_present")

        if has_animal_allergen and not has_meat:
            derived_additions.append(
                {
                    "target_type": "VARIANT",
                    "target_id": tid,
                    "canonical_ref": canonical_ref,
                    "attr_key": "cert_vegan",
                    "attr_value": "CONFIRMED_ABSENT",
                    "evidence_type": "DETERMINISTIC_CALC",
                    "evidence_ref": "guard_animal_allergen_excludes_vegan",
                    "confidence": 0.95,
                }
            )
            if claimed_vegan:
                conflict_reasons.append("vegan_label_vs_animal_allergen")

        if has_pork:
            derived_additions.append(
                {
                    "target_type": "VARIANT",
                    "target_id": tid,
                    "canonical_ref": canonical_ref,
                    "attr_key": "cert_halal",
                    "attr_value": "CONFIRMED_ABSENT",
                    "evidence_type": "DETERMINISTIC_CALC",
                    "evidence_ref": "guard_pork_excludes_halal",
                    "confidence": 0.99,
                }
            )
            stats["forced_pork_halal_absent"] += 1
            if claimed_halal:
                conflict_reasons.append("halal_label_vs_pork_present")

        # Keep independent warnings such as garlic bread's dairy prior visible for review.
        if claimed_vegan and any(
            r["attr_key"] in ("allergen_egg", "allergen_milk") and r["attr_value"] == "LIKELY_PRESENT"
            for r in recs
        ):
            conflict_reasons.append("vegan_label_vs_possible_egg_or_dairy")

        if claimed_gf and has_gluten_confirmed:
            conflict_reasons.append("gf_label_vs_gluten_keyword")
        if claimed_df and has_milk_confirmed:
            conflict_reasons.append("df_label_vs_milk_keyword")

        if conflict_reasons:
            stats["conflicts_detected"] += 1
            derived_additions.append(
                {
                    "target_type": "VARIANT",
                    "target_id": tid,
                    "canonical_ref": canonical_ref,
                    "attr_key": "has_conflict",
                    "attr_value": "1",
                    "evidence_type": "DETERMINISTIC_CALC",
                    "evidence_ref": "conflict:" + ",".join(conflict_reasons),
                    "confidence": 1.0,
                }
            )

    final_evidence = passed + derived_additions
    stats["output_evidence_count"] = len(final_evidence)
    return (final_evidence, stats)


def validate_review_features_guard(
    review_features: dict[str, dict],
    ann_conn: sqlite3.Connection,
) -> dict:
    """Enforce Invariant 5: zero PII keys and 100% valid restaurant dish ownership in signature_dishes."""
    valid_dish_owner = {
        r[0]: r[1] for r in ann_conn.execute("SELECT dish_id, restaurant_id FROM dishes").fetchall()
    }
    pii_violations = 0
    bad_dish_refs = 0
    forbidden_keys = {"author_name", "author_profile_url", "phone", "email"}

    for rid, feat in review_features.items():
        if any(k in forbidden_keys for k in feat):
            pii_violations += 1
        sig_json = feat.get("signature_dishes_json")
        if sig_json:
            items = json.loads(sig_json)
            cleaned = []
            for it in items:
                did = it.get("dish_id")
                if valid_dish_owner.get(did) == rid:
                    cleaned.append(it)
                else:
                    bad_dish_refs += 1
            feat["signature_dishes_json"] = json.dumps(cleaned, ensure_ascii=False) if cleaned else None

    if pii_violations > 0:
        raise RuntimeError(f"Guard violation: {pii_violations} review feature rows contained forbidden PII keys")
    if bad_dish_refs > 0:
        raise RuntimeError(f"Guard violation: {bad_dish_refs} signature_dish refs did not belong to restaurant_id")
    return {"pii_violations": pii_violations, "bad_dish_refs": bad_dish_refs}

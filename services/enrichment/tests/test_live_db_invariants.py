"""Full-database invariant verification suite (Opus §4.6: 0 unverified ABSENT/certs, 0 PII, 100% FK/ownership)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
ANN_SQLITE = REPO_ROOT / "data" / "annotated" / "large_lunch_annotated.sqlite"

pytestmark = pytest.mark.skipif(not ANN_SQLITE.exists(), reason="Local annotated SQLite DB not present")


@pytest.fixture(scope="module")
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(ANN_SQLITE.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def test_zero_foreign_key_violations(db: sqlite3.Connection) -> None:
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_zero_unverified_confirmed_absent_allergens(db: sqlite3.Connection) -> None:
    bad = db.execute(
        """
        SELECT COUNT(*) FROM item_attribute_evidence
        WHERE attr_key LIKE 'allergen_%'
          AND attr_value = 'CONFIRMED_ABSENT'
          AND evidence_type NOT IN ('MENU_LABEL', 'HUMAN')
        """
    ).fetchone()[0]
    assert bad == 0


def test_zero_unverified_strict_certs(db: sqlite3.Connection) -> None:
    bad = db.execute(
        """
        SELECT COUNT(*) FROM item_attribute_evidence
        WHERE attr_key IN ('cert_vegetarian', 'cert_vegan', 'cert_halal', 'cert_gluten_free')
          AND attr_value = 'CONFIRMED_PRESENT'
          AND evidence_type NOT IN ('MENU_LABEL', 'HUMAN')
        """
    ).fetchone()[0]
    assert bad == 0


def test_zero_low_ocr_confirmed_absent_or_certs(db: sqlite3.Connection) -> None:
    bad = db.execute(
        """
        SELECT COUNT(*) FROM item_attribute_evidence
        WHERE evidence_type = 'MENU_LABEL'
          AND evidence_ref LIKE '%|ocr:LOW%'
          AND (
              (attr_key LIKE 'allergen_%' AND attr_value = 'CONFIRMED_ABSENT')
              OR attr_key IN ('cert_vegetarian', 'cert_vegan', 'cert_halal', 'cert_gluten_free')
          )
        """
    ).fetchone()[0]
    assert bad == 0


def test_meat_excludes_veg_and_pork_excludes_halal_across_entire_db(db: sqlite3.Connection) -> None:
    bad_veg = db.execute(
        """
        SELECT COUNT(*) FROM dish_filter_facets
        WHERE (
            protein_pork = 'PRESENT' OR protein_beef = 'PRESENT' OR protein_chicken = 'PRESENT'
            OR protein_lamb_goat = 'PRESENT' OR protein_seafood = 'PRESENT' OR protein_other_poultry = 'PRESENT'
        )
        AND (cert_vegetarian != 'CONFIRMED_ABSENT' OR cert_vegan != 'CONFIRMED_ABSENT')
        """
    ).fetchone()[0]
    assert bad_veg == 0

    bad_halal = db.execute(
        """
        SELECT COUNT(*) FROM dish_filter_facets
        WHERE protein_pork = 'PRESENT' AND cert_halal != 'CONFIRMED_ABSENT'
        """
    ).fetchone()[0]
    assert bad_halal == 0


def test_zero_sub_cuisine_outside_chinese(db: sqlite3.Connection) -> None:
    bad = db.execute(
        "SELECT COUNT(*) FROM restaurant_profile WHERE cuisine_group != 'CHINESE' AND sub_cuisine IS NOT NULL"
    ).fetchone()[0]
    assert bad == 0


def test_phase0_channel_fees_and_photo_freshness_and_cents(db: sqlite3.Connection) -> None:
    fee_cnt = db.execute("SELECT COUNT(*) FROM channel_fee_observation").fetchone()[0]
    assert fee_cnt == 48

    bad_fresh = db.execute(
        """
        SELECT COUNT(*) FROM prices
        WHERE source_channel = 'GOOGLE_MAPS'
          AND extraction_method IN ('CV_VLM_OCR', 'CV_DISH_VISION')
          AND (evidence_age != 'UNKNOWN' OR freshness_state != 'UNKNOWN')
        """
    ).fetchone()[0]
    assert bad_fresh == 0

    bad_cents = db.execute(
        """
        SELECT COUNT(*) FROM prices
        WHERE base_price IS NOT NULL
          AND (base_price_cents IS NULL OR ABS(base_price_cents - ROUND(CAST(base_price AS REAL) * 100)) > 0)
        """
    ).fetchone()[0]
    assert bad_cents == 0


def test_review_features_internal_only_and_valid_dish_ownership(db: sqlite3.Connection) -> None:
    non_internal = db.execute("SELECT COUNT(*) FROM restaurant_review_features WHERE is_internal_only != 1").fetchone()[0]
    assert non_internal == 0

    owners = {r[0]: r[1] for r in db.execute("SELECT dish_id, restaurant_id FROM dishes")}
    for r in db.execute("SELECT restaurant_id, signature_dishes_json FROM restaurant_review_features WHERE signature_dishes_json IS NOT NULL"):
        for item in json.loads(r["signature_dishes_json"]):
            assert owners.get(item["dish_id"]) == r["restaurant_id"]


def test_all_99_restaurants_have_profiles_and_review_feature_rows(db: sqlite3.Connection) -> None:
    assert db.execute("SELECT COUNT(*) FROM restaurant_profile").fetchone()[0] == 99
    assert db.execute("SELECT COUNT(*) FROM restaurant_review_features").fetchone()[0] == 99


def test_p0_a_seafood_protein_always_implies_marine_allergen(db: sqlite3.Connection) -> None:
    bad = db.execute(
        """
        SELECT COUNT(*) FROM dish_filter_facets
        WHERE protein_seafood IN ('PRESENT', 'LIKELY_PRESENT')
          AND allergen_fish NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
          AND allergen_crustacea NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
          AND allergen_mollusc NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
        """
    ).fetchone()[0]
    assert bad == 0


def test_p0_a_all_sashimi_sushi_and_fish_variants_are_non_absent(db: sqlite3.Connection) -> None:
    """All true sashimi/chirashi/nigiri/salmon/tuna/maguro/fishball/flatfish/crabstick variants
    must have allergen_fish IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT') and never CONFIRMED_ABSENT.
    """
    rows = db.execute(
        """
        SELECT d.name_original, d.name_zh, d.description, f.variant_key, f.allergen_fish
        FROM dish_filter_facets f
        JOIN dishes d ON d.dish_id = f.dish_id
        WHERE (
            lower(d.name_original) LIKE '%sashimi%'
            OR lower(d.name_original) LIKE '%chirashi%'
            OR lower(d.name_original) LIKE '%nigiri%'
            OR lower(d.name_original) LIKE '%salmon%'
            OR lower(d.name_original) LIKE '%tuna%'
            OR lower(d.name_original) LIKE '%maguro%'
            OR lower(d.name_original) LIKE '%fishball%'
            OR lower(d.name_original) LIKE '%flatfish%'
            OR lower(d.name_original) LIKE '%crabstick%'
            OR lower(d.name_original) LIKE '%flounder%'
            OR d.name_original LIKE '%刺身%'
            OR d.name_original LIKE '%三文鱼%'
            OR d.name_original LIKE '%金枪鱼%'
            OR d.name_original LIKE '%鳗鱼%'
            OR d.name_original LIKE '%鲮鱼%'
            OR d.name_original LIKE '%炸鱼仔%'
        )
        """
    ).fetchall()
    assert len(rows) >= 35
    masked_phrases = ("avocado nigiri", "inari nigiri", "kappa nigiri", "cucumber nigiri", "vegan fish", "鱼香", "魚香")
    bad = []
    for r in rows:
        title = (r["name_original"] or "").lower()
        if any(m in title for m in masked_phrases):
            continue
        if r["allergen_fish"] not in ("CONFIRMED_PRESENT", "LIKELY_PRESENT"):
            bad.append((r["name_original"], r["variant_key"], r["allergen_fish"]))
    assert bad == []


def test_p0_d_v5_price_conditions_and_budget_exclusion(db: sqlite3.Connection) -> None:
    # V5 schema migration & facet_verification must be present
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "facet_verification" in tables
    v5_mig = db.execute(
        "SELECT COUNT(*) FROM schema_migrations WHERE version = 'V5__catalog_releases_and_strict_verification'"
    ).fetchone()[0]
    assert v5_mig == 1

    # Non-VALID price rows must NEVER be stamped STANDARD
    bad_non_valid = db.execute(
        "SELECT COUNT(*) FROM prices WHERE price_status != 'VALID' AND price_condition = 'STANDARD'"
    ).fetchone()[0]
    assert bad_non_valid == 0

    # Time-window 4pm variants must NEVER be stamped STANDARD
    bad_4pm = db.execute(
        """
        SELECT COUNT(*) FROM prices
        WHERE (lower(variant_key) LIKE '%4pm%' OR lower(coalesce(variant_label, '')) LIKE '%4pm%')
          AND price_condition = 'STANDARD'
        """
    ).fetchone()[0]
    assert bad_4pm == 0

    # MEMBER_ONLY and UNKNOWN must NEVER appear in budget candidates view
    leaked = db.execute(
        "SELECT COUNT(*) FROM v_strict_budget_candidates WHERE price_condition IN ('MEMBER_ONLY', 'UNKNOWN')"
    ).fetchone()[0]
    assert leaked == 0

    # Product decision (Opus P2-3): Sundeck GUEST prices count toward restaurant budget_tier & budget candidates
    sundeck = db.execute(
        """
        SELECT rp.typical_main_price_dinein, rp.price_sample_size_dinein, rp.budget_tier
        FROM restaurants r JOIN restaurant_profile rp ON rp.restaurant_id = r.restaurant_id
        WHERE r.name_original = 'Sundeck Brasserie, The Juniors Kingsford'
        """
    ).fetchone()
    assert sundeck is not None
    assert sundeck["typical_main_price_dinein"] is not None
    assert sundeck["price_sample_size_dinein"] >= 5
    assert sundeck["budget_tier"] != "UNKNOWN"
    guest_in_view = db.execute(
        "SELECT COUNT(*) FROM v_strict_budget_candidates WHERE price_condition = 'GUEST'"
    ).fetchone()[0]
    assert guest_in_view > 0


def test_p0_a_live_db_shellfish_plurals_and_non_veg_laksa_tom_yum_california_covered(db: sqlite3.Connection) -> None:
    """Independent ingredient audit (Astra A1 / Opus P0-1..P0-3): plural seafood words and
    non-vegetarian laksa / tom yum / california roll items must not leave all 3 marine allergens UNKNOWN.
    """
    bad_plurals = db.execute(
        """
        SELECT d.name_original, f.variant_key
        FROM dish_filter_facets f
        JOIN dishes d ON d.dish_id = f.dish_id
        WHERE (lower(coalesce(d.name_original, '') || ' ' || coalesce(d.description, '')) LIKE '%shrimps%'
            OR lower(coalesce(d.name_original, '') || ' ' || coalesce(d.description, '')) LIKE '%squids%')
          AND f.allergen_fish NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
          AND f.allergen_crustacea NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
          AND f.allergen_mollusc NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
        """
    ).fetchall()
    assert [tuple(r) for r in bad_plurals] == []

    bad_non_veg = db.execute(
        """
        SELECT d.name_original, f.variant_key
        FROM dish_filter_facets f
        JOIN dishes d ON d.dish_id = f.dish_id
        WHERE (lower(d.name_original) LIKE '%laksa%'
            OR lower(d.name_original) LIKE '%tom yum%'
            OR lower(d.name_original) LIKE '%california%roll%'
            OR d.name_original LIKE '%冬阴功%'
            OR d.name_original LIKE '%叻沙%')
          AND f.cert_vegetarian != 'CONFIRMED_PRESENT'
          AND f.cert_vegan != 'CONFIRMED_PRESENT'
          AND lower(f.variant_key) NOT IN ('vegetables', 'vetgetables', 'vegetables_tofu', 'tofu_vegetables', 'vegetarian', 'vegan', 'tofu')
          AND f.allergen_fish NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
          AND f.allergen_crustacea NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')
        """
    ).fetchall()
    assert [tuple(r) for r in bad_non_veg] == []

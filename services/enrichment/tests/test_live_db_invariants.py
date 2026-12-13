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

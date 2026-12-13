"""Only synthetic inputs are used. No local annotations or production database required."""

import json
import sqlite3

import pytest

from services.enrichment.eval_gold_set import evaluate_gold_file, sample_stratified_300
from services.enrichment.tier2 import PEAL_ALLERGENS, PROTEIN_KEYS


@pytest.fixture
def database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    columns = ", ".join(f"{key} TEXT DEFAULT 'UNKNOWN'" for key in (*PEAL_ALLERGENS, *PROTEIN_KEYS))
    conn.executescript(f"""
        CREATE TABLE dishes(dish_id, name_original, description, dish_type);
        CREATE TABLE prices(dish_id, variant_key, variant_label);
        CREATE TABLE restaurant_profile(restaurant_id, cuisine_group);
        CREATE TABLE dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class, {columns});
        INSERT INTO dishes VALUES ('d1', 'Demo', 'Testing', 'CLASSIFIER_OUTPUT');
        INSERT INTO prices VALUES ('d1', 'REGULAR', 'Regular');
        INSERT INTO restaurant_profile VALUES ('r1', 'CLASSIFIER_OUTPUT');
        INSERT INTO dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class, allergen_fish)
            VALUES ('d1', 'REGULAR', 'r1', 'MILD', 'SINGLE', 'LIKELY_PRESENT');
    """)
    yield conn
    conn.close()


def test_blind_sample_hides_all_predictions_and_never_fabricates_a_reviewer(database, tmp_path):
    rows = sample_stratified_300(database)
    assert rows == [{"dish_id": "d1", "variant_key": "REGULAR", "name_original": "Demo", "description": "Testing",
                     "variant_label": "Regular", "annotator": None, "annotated_at": None, "guideline_version": None,
                     "blind": None, "gold": None}]
    path = tmp_path / "sheet.json"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="incomplete"):
        evaluate_gold_file(database, path)


def test_legacy_or_unblinded_samples_can_only_report_agreement(database, tmp_path):
    row = sample_stratified_300(database)[0]
    row["gold"] = {"proteins": [], "allergens_positive": ["allergen_milk"], "spice_level": "MILD", "portion_class": "SINGLE"}
    path = tmp_path / "sheet.json"
    path.write_text(json.dumps([row]))
    report = evaluate_gold_file(database, path)
    assert report["evaluation_mode"] == "SELF_CHECK_ONLY"
    assert "precision" not in json.dumps(report)
    assert report["allergen_label_agreement"] == round(10 / 12, 4)

    row.update(blind=True, annotator="test-only", annotated_at="2026-12-12T00:00:00Z", guideline_version="test")
    path.write_text(json.dumps([row]))
    report = evaluate_gold_file(database, path)
    assert report["evaluation_mode"] == "BLIND_REVIEW_DECLARED"
    assert report["independence_verified"] is False
    assert report["allergen_positive_micro"]["f1"] == 0
    assert report["protein_micro"]["precision"] is None

    row["allergen_fish"] = "LIKELY_PRESENT"
    path.write_text(json.dumps([row]))
    assert evaluate_gold_file(database, path)["evaluation_mode"] == "SELF_CHECK_ONLY"

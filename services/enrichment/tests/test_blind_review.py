"""Only synthetic inputs are used. No local annotations or production database required."""

import json
import sqlite3

import pytest

from services.enrichment.eval_gold_set import (
    evaluate_for_acceptance,
    evaluate_gold_file,
    main as eval_main,
    sample_stratified_300,
)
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


@pytest.mark.parametrize(
    "overrides",
    [
        {"blind": False},
        {"blind": None},
        {"blind": "true"},
        {"annotator": ""},
        {"annotated_at": "2026-12-12"},
        {"guideline_version": None},
        {"allergen_fish": "LIKELY_PRESENT"},
        {"pred_allergen_fish": "LIKELY_PRESENT"},
        {"Allergen_fish": "LIKELY_PRESENT"},
        {"has_offal": "UNKNOWN"},
        {"has_conflict": 0},
        {"wilson_score": "0.85"},
        {"predictions": {"allergen_fish": "LIKELY_PRESENT"}},
        {"gold": {"proteins": [], "allergens_positive": ["allergen_fish"], "spice_level": "MILD", "portion_class": "SINGLE", "pred_allergen_fish": "LIKELY_PRESENT"}},
    ],
)
def test_acceptance_rejects_non_blind_or_leaked_gold_sets(database, tmp_path, overrides):
    row = sample_stratified_300(database)[0]
    row.update(
        blind=True,
        annotator="human-reviewer-1",
        annotated_at="2026-12-13T10:00:00+11:00",
        guideline_version="v5-blind-1.0",
        gold={"proteins": [], "allergens_positive": ["allergen_fish"], "spice_level": "MILD", "portion_class": "SINGLE"},
    )
    row.update(overrides)
    path = tmp_path / "non_blind.json"
    path.write_text(json.dumps([row]), encoding="utf-8")

    with pytest.raises(ValueError, match="Blind acceptance rejected"):
        evaluate_for_acceptance(database, path)

    self_check = evaluate_gold_file(database, path, require_blind=False)
    assert self_check["evaluation_mode"] == "SELF_CHECK_ONLY"
    assert self_check["metric_label"] == "自检一致率"
    assert self_check["acceptance_status"] == "REJECTED"
    assert self_check["acceptance_passed"] is False
    assert "precision" not in json.dumps(self_check).lower()
    assert "recall" not in json.dumps(self_check).lower()


def test_cli_rejects_non_blind_gold_set_by_default(monkeypatch, tmp_path):
    db_path = tmp_path / "mini.sqlite"
    conn = sqlite3.connect(db_path)
    columns = ", ".join(f"{key} TEXT DEFAULT 'UNKNOWN'" for key in (*PEAL_ALLERGENS, *PROTEIN_KEYS))
    conn.executescript(f"""
        CREATE TABLE dishes(dish_id, name_original, description, dish_type);
        CREATE TABLE prices(dish_id, variant_key, variant_label);
        CREATE TABLE restaurant_profile(restaurant_id, cuisine_group);
        CREATE TABLE dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class, {columns});
        INSERT INTO dishes VALUES ('d1', 'Sashimi Twelve', '12 pcs', 'SUSHI_SASHIMI');
        INSERT INTO prices VALUES ('d1', 'REGULAR', 'Regular');
        INSERT INTO restaurant_profile VALUES ('r1', 'JAPANESE');
        INSERT INTO dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class, allergen_fish)
            VALUES ('d1', 'REGULAR', 'r1', 'NONE', 'SINGLE', 'LIKELY_PRESENT');
    """)
    conn.commit()
    conn.close()

    gold_path = tmp_path / "unblind.json"
    gold_path.write_text(
        json.dumps([
            {
                "dish_id": "d1",
                "variant_key": "REGULAR",
                "name_original": "Sashimi Twelve",
                "description": "12 pcs",
                "variant_label": "Regular",
                "annotator": "test",
                "annotated_at": "2026-12-13T10:00:00Z",
                "guideline_version": "v5",
                "blind": False,
                "gold": {
                    "proteins": ["protein_seafood"],
                    "allergens_positive": ["allergen_fish"],
                    "spice_level": "NONE",
                    "portion_class": "SINGLE",
                },
            }
        ]),
        encoding="utf-8",
    )

    import services.enrichment.eval_gold_set as eval_mod

    monkeypatch.setattr(eval_mod, "ANN_SQLITE", db_path)
    monkeypatch.setattr(eval_mod, "EVAL_REPORT_PATH", tmp_path / "report.json")
    assert eval_main(["evaluate", "--gold", str(gold_path)]) == 2
    # Failure writes a non-passing report rather than leaving a stale green report behind
    written = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert written["gold_300_eval"]["acceptance_passed"] is False

    # Missing default gold file MUST exit 2 (never silently succeed)
    monkeypatch.setattr(eval_mod, "GOLD_PATH", tmp_path / "missing_gold.json")
    assert eval_main(["evaluate"]) == 2


def test_blind_thresholds_and_malformed_rows_never_pass_acceptance(database, tmp_path):
    # 1. Valid blind schema with 0.0 allergen recall must NOT set acceptance_passed=True
    row = sample_stratified_300(database)[0]
    row.update(
        blind=True,
        annotator="human-1",
        annotated_at="2026-12-13T10:00:00Z",
        guideline_version="v5",
        gold={"proteins": [], "allergens_positive": ["allergen_lupin"], "spice_level": "MILD", "portion_class": "SINGLE"},
    )
    path = tmp_path / "zero_recall.json"
    path.write_text(json.dumps([row]), encoding="utf-8")
    rep = evaluate_for_acceptance(database, path)
    assert rep["evaluation_mode"] == "BLIND_REVIEW_DECLARED"
    assert rep["thresholds_met"]["allergen_recall_ge_0_85"] is False
    assert rep["thresholds_met"]["all_met"] is False
    assert rep["acceptance_status"] == "FAILED_THRESHOLDS"
    assert rep["acceptance_passed"] is False

    # 2. Malformed rows (missing dish_id, boolean spice_level, blank portion_class, duplicate JSON keys)
    for bad_text in (
        '[{"variant_key":"REGULAR","gold":{"proteins":[],"allergens_positive":[],"spice_level":"MILD","portion_class":"SINGLE"}}]',
        '[{"dish_id":"d1","variant_key":"REGULAR","gold":{"proteins":[],"allergens_positive":[],"spice_level":true,"portion_class":"SINGLE"}}]',
        '[{"dish_id":"d1","variant_key":"REGULAR","gold":{"proteins":[],"allergens_positive":[],"spice_level":"MILD","portion_class":"   "}}]',
        '[{"dish_id":"d1","dish_id":"d1","variant_key":"REGULAR","gold":{"proteins":[],"allergens_positive":[],"spice_level":"MILD","portion_class":"SINGLE"}}]',
        '[null]',
    ):
        bad_path = tmp_path / "bad.json"
        bad_path.write_text(bad_text, encoding="utf-8")
        with pytest.raises(ValueError):
            evaluate_gold_file(database, bad_path)


def test_stratified_sampler_covers_all_small_strata_without_truncation() -> None:
    """Astra B4: floor-1 allocation must cover EVERY non-empty stratum when #strata <= target_size."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    columns = ", ".join(f"{key} TEXT DEFAULT 'UNKNOWN'" for key in (*PEAL_ALLERGENS, *PROTEIN_KEYS))
    conn.executescript(f"""
        CREATE TABLE dishes(dish_id, name_original, description, dish_type);
        CREATE TABLE prices(dish_id, variant_key, variant_label);
        CREATE TABLE restaurant_profile(restaurant_id, cuisine_group);
        CREATE TABLE dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class, {columns});
    """)
    # 1 giant stratum (500 rows) + 19 small strata (1 row each) -> target_size=30 must cover all 20 strata!
    conn.execute("INSERT INTO restaurant_profile VALUES ('r0', 'CHINESE')")
    for i in range(500):
        did = f"big_{i}"
        conn.execute("INSERT INTO dishes VALUES (?, ?, '', 'NOODLES')", (did, f"Noodle {i}"))
        conn.execute("INSERT INTO prices VALUES (?, 'REGULAR', 'Regular')", (did,))
        conn.execute("INSERT INTO dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class) VALUES (?, 'REGULAR', 'r0', 'NONE', 'SINGLE')", (did,))
    for s in range(1, 20):
        rid = f"r{s}"
        did = f"small_{s}"
        conn.execute("INSERT INTO restaurant_profile VALUES (?, ?)", (rid, f"CUISINE_{s}"))
        conn.execute("INSERT INTO dishes VALUES (?, ?, '', 'SUSHI_SASHIMI')", (did, f"Small {s}"))
        conn.execute("INSERT INTO prices VALUES (?, 'REGULAR', 'Regular')", (did,))
        conn.execute("INSERT INTO dish_filter_facets(dish_id, variant_key, restaurant_id, spice_level, portion_class) VALUES (?, 'REGULAR', ?, 'NONE', 'SINGLE')", (did, rid))
    conn.commit()

    sample = sample_stratified_300(conn, seed=20261213, target_size=30)
    assert len(sample) == 30
    sampled_ids = {row["dish_id"] for row in sample}
    for s in range(1, 20):
        assert f"small_{s}" in sampled_ids
    conn.close()

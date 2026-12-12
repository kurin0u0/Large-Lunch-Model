"""Stratified 300-dish Gold Standard sampler & Precision/Recall evaluator (Opus §4.6),
plus 10-restaurant median price & budget tier audit."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import json
from pathlib import Path
import random
import sqlite3
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.enrichment.tier2 import PEAL_ALLERGENS, PROTEIN_KEYS

ANN_SQLITE = REPO_ROOT / "data" / "annotated" / "large_lunch_annotated.sqlite"
ENRICH_DIR = REPO_ROOT / "data" / "annotated" / "enrichment"
GOLD_PATH = ENRICH_DIR / "gold_set_300.json"
EVAL_REPORT_PATH = ENRICH_DIR / "gold_eval_report.json"


def sample_stratified_300(conn: sqlite3.Connection, seed: int = 20261212) -> list[dict]:
    """Deterministically sample 300 `(dish_id, variant_key)` rows stratified by `cuisine_group × dish_type`."""
    rows = conn.execute(
        """
        SELECT
            f.dish_id, f.variant_key, r.name_original AS restaurant,
            rp.cuisine_group, d.dish_type, d.name_original, d.name_zh, d.name_en,
            d.description, d.menu_label_raw_json,
            (SELECT MAX(variant_label) FROM prices p WHERE p.dish_id=f.dish_id AND p.variant_key=f.variant_key) AS variant_label,
            (SELECT MAX(base_price) FROM prices p WHERE p.dish_id=f.dish_id AND p.variant_key=f.variant_key AND p.price_status='VALID') AS price,
            f.protein_pork, f.protein_beef, f.protein_chicken, f.protein_lamb_goat, f.protein_seafood, f.protein_other_poultry,
            f.allergen_peanut, f.allergen_tree_nut, f.allergen_milk, f.allergen_egg,
            f.allergen_sesame, f.allergen_fish, f.allergen_crustacea, f.allergen_mollusc,
            f.allergen_soy, f.allergen_lupin, f.allergen_wheat, f.allergen_gluten,
            f.cert_vegetarian, f.cert_vegan, f.cert_halal, f.cert_gluten_free,
            f.spice_level, f.portion_class
        FROM dish_filter_facets f
        JOIN dishes d ON d.dish_id = f.dish_id
        JOIN restaurants r ON r.restaurant_id = f.restaurant_id
        JOIN restaurant_profile rp ON rp.restaurant_id = f.restaurant_id
        ORDER BY f.dish_id, f.variant_key
        """
    ).fetchall()

    by_strata: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by_strata[(r["cuisine_group"], r["dish_type"])].append(dict(r))

    rng = random.Random(seed)
    total = len(rows)
    selected: list[dict] = []
    used_keys: set[tuple[str, str]] = set()

    # Proportional allocation with floor 1 for non-trivial strata
    strata_sorted = sorted(by_strata.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for (cg, dt), items in strata_sorted:
        rng.shuffle(items)
        quota = max(1, round(300 * len(items) / total))
        for it in items[:quota]:
            k = (it["dish_id"], it["variant_key"])
            if k not in used_keys and len(selected) < 300:
                used_keys.add(k)
                selected.append(it)

    # Top up or trim to exact 300
    if len(selected) < 300:
        rest = [dict(r) for r in rows if (r["dish_id"], r["variant_key"]) not in used_keys]
        rng.shuffle(rest)
        selected.extend(rest[: 300 - len(selected)])
    return selected[:300]


def evaluate_gold_file(conn: sqlite3.Connection, gold_path: Path) -> dict:
    """Compute per-label Precision, Recall, F1 comparing live DB `dish_filter_facets` against `gold_set_300.json`."""
    gold_items = json.loads(gold_path.read_text(encoding="utf-8"))
    facets = {}
    for r in conn.execute("SELECT * FROM dish_filter_facets"):
        facets[(r["dish_id"], r["variant_key"])] = dict(r)

    # Aggregate protein precision/recall (positive = PRESENT) and allergen positive precision/recall (positive = CONFIRMED_PRESENT | LIKELY_PRESENT)
    def calc_prf(tp: int, fp: int, fn: int) -> dict:
        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 1.0
        return {"tp": tp, "fp": fp, "fn": fn, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}

    prot_counts = {pk: [0, 0, 0] for pk in PROTEIN_KEYS}
    all_counts = {ak: [0, 0, 0] for ak in PEAL_ALLERGENS}
    spice_exact = 0
    portion_exact = 0
    tot_eval = 0

    for g in gold_items:
        f = facets.get((g["dish_id"], g["variant_key"]))
        if not f:
            continue
        tot_eval += 1
        gt = g["gold"]
        for pk in PROTEIN_KEYS:
            pred_pos = f[pk] == "PRESENT"
            gold_pos = pk in gt["proteins"]
            if pred_pos and gold_pos:
                prot_counts[pk][0] += 1
            elif pred_pos and not gold_pos:
                prot_counts[pk][1] += 1
            elif not pred_pos and gold_pos:
                prot_counts[pk][2] += 1

        for ak in PEAL_ALLERGENS:
            pred_pos = f[ak] in ("CONFIRMED_PRESENT", "LIKELY_PRESENT")
            gold_pos = ak in gt["allergens_positive"]
            if pred_pos and gold_pos:
                all_counts[ak][0] += 1
            elif pred_pos and not gold_pos:
                all_counts[ak][1] += 1
            elif not pred_pos and gold_pos:
                all_counts[ak][2] += 1

        if f["spice_level"] == gt["spice_level"]:
            spice_exact += 1
        if f["portion_class"] == gt["portion_class"]:
            portion_exact += 1

    p_tp = sum(v[0] for v in prot_counts.values())
    p_fp = sum(v[1] for v in prot_counts.values())
    p_fn = sum(v[2] for v in prot_counts.values())

    a_tp = sum(v[0] for v in all_counts.values())
    a_fp = sum(v[1] for v in all_counts.values())
    a_fn = sum(v[2] for v in all_counts.values())

    return {
        "evaluated_items": tot_eval,
        "protein_micro": calc_prf(p_tp, p_fp, p_fn),
        "protein_per_label": {pk: calc_prf(*v) for pk, v in prot_counts.items()},
        "allergen_positive_micro": calc_prf(a_tp, a_fp, a_fn),
        "allergen_per_label": {ak: calc_prf(*v) for ak, v in all_counts.items()},
        "spice_exact_acc": round(spice_exact / tot_eval, 4) if tot_eval else 0.0,
        "portion_exact_acc": round(portion_exact / tot_eval, 4) if tot_eval else 0.0,
    }


def verify_10_restaurants_budget(conn: sqlite3.Connection) -> dict:
    """Independently recompute single-person standard main-dish medians for 10 diverse restaurants and assert budget_tier agreement."""
    target_names = [
        "88 Asian Food",
        "Ayam Goreng 99",
        "Banh Mi Co Ba",
        "Basilico pizza and pasta",
        "Betawi's Kitchen Indonesian Restaurant",
        "Khao Thai Kensington",
        "McDonald's Kingsford",
        "Oyama Ramen",
        "Sundeck Brasserie, The Juniors Kingsford",
        "Yummy Pepper House",
    ]
    checks = []
    all_match = True
    for name in target_names:
        row = conn.execute(
            """
            SELECT r.restaurant_id, r.name_original, rp.typical_main_price_dinein,
                   rp.typical_main_price_delivery, rp.price_sample_size_dinein,
                   rp.price_sample_size_delivery, rp.budget_tier
            FROM restaurants r JOIN restaurant_profile rp ON rp.restaurant_id = r.restaurant_id
            WHERE r.name_original = ?
            """,
            (name,),
        ).fetchone()
        assert row is not None, f"Missing restaurant {name}"
        # Independently compute median from prices + dishes + dish_filter_facets
        m_vals = []
        for ch in ("GOOGLE_MAPS", "UBER_EATS"):
            vals = [
                Decimal(x[0])
                for x in conn.execute(
                    """
                    SELECT p.base_price FROM prices p
                    JOIN dishes d ON d.dish_id = p.dish_id
                    JOIN dish_filter_facets f ON f.dish_id = p.dish_id AND f.variant_key = p.variant_key
                    WHERE p.restaurant_id = ? AND p.source_channel = ?
                      AND p.price_status = 'VALID' AND p.price_condition = 'STANDARD'
                      AND p.is_placeholder = 0 AND p.base_price_cents > 0
                      AND d.dish_type NOT IN ('BEVERAGE', 'ADDON_SIDE', 'DESSERT', 'OTHER')
                      AND f.portion_class NOT IN ('SHARED_MULTI', 'CATERING')
                      AND NOT (d.dish_type = 'APPETIZER_SNACK' AND p.base_price_cents < 600)
                    """,
                    (row["restaurant_id"], ch),
                ).fetchall()
            ]
            vals.sort()
            if len(vals) >= 5:
                mid = len(vals) // 2
                med = vals[mid] if len(vals) % 2 == 1 else (vals[mid - 1] + vals[mid]) / Decimal("2")
                m_vals.append(f"{med.quantize(Decimal('0.01')):.2f}")
            else:
                m_vals.append(None)

        ind_dinein, ind_deliv = m_vals
        ref = Decimal(ind_dinein) if ind_dinein else (Decimal(ind_deliv) if ind_deliv else None)
        if ref is None:
            ind_tier = "UNKNOWN"
        elif ref < Decimal("15.00"):
            ind_tier = "UNDER_15"
        elif ref <= Decimal("22.00"):
            ind_tier = "15_TO_22"
        elif ref <= Decimal("30.00"):
            ind_tier = "22_TO_30"
        else:
            ind_tier = "OVER_30"

        ok = (
            ind_dinein == row["typical_main_price_dinein"]
            and ind_deliv == row["typical_main_price_delivery"]
            and ind_tier == row["budget_tier"]
        )
        if not ok:
            all_match = False
        checks.append(
            {
                "restaurant": name,
                "dinein_median": row["typical_main_price_dinein"],
                "delivery_median": row["typical_main_price_delivery"],
                "budget_tier": row["budget_tier"],
                "independent_tier": ind_tier,
                "match": ok,
            }
        )
    return {"all_10_match": all_match, "checks": checks}


def main() -> int:
    conn = sqlite3.connect(ANN_SQLITE)
    conn.row_factory = sqlite3.Row
    if len(sys.argv) > 1 and sys.argv[1] == "sample":
        items = sample_stratified_300(conn)
        ENRICH_DIR.mkdir(parents=True, exist_ok=True)
        (ENRICH_DIR / "gold_sample_300_raw.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Sampled {len(items)} stratified variants across {len({i['cuisine_group'] for i in items})} cuisines.")
    elif GOLD_PATH.exists():
        ev = evaluate_gold_file(conn, GOLD_PATH)
        p10 = verify_10_restaurants_budget(conn)
        out = {"gold_300_eval": ev, "ten_restaurant_price_audit": p10}
        EVAL_REPORT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        p10 = verify_10_restaurants_budget(conn)
        print(json.dumps(p10, ensure_ascii=False, indent=2))
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

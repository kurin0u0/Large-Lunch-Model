"""Blind sampler, annotation consistency check and ten-restaurant price audit.

Run `python services/enrichment/eval_gold_set.py sample` to create a new blind
worksheet. Each annotator fills annotator, annotated_at (ISO timestamp with zone),
guideline_version and blind, plus gold with proteins and allergens_positive
lists and spice_level / portion_class values. Keep these files local. Evaluate
a completed copy with `--gold PATH`. Metadata is a declaration, not proof.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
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
BLIND_PATH = ENRICH_DIR / "gold_sample_300_blind.json"
EVAL_REPORT_PATH = ENRICH_DIR / "gold_eval_report.json"


def sample_stratified_300(conn: sqlite3.Connection, seed: int = 20261212) -> list[dict]:
    """Deterministically sample 300 `(dish_id, variant_key)` rows stratified by `cuisine_group × dish_type`."""
    rows = conn.execute(
        """
        SELECT
            f.dish_id, f.variant_key, rp.cuisine_group, d.dish_type, d.name_original, d.description,
            (SELECT MAX(variant_label) FROM prices p WHERE p.dish_id=f.dish_id AND p.variant_key=f.variant_key) AS variant_label
        FROM dish_filter_facets f
        JOIN dishes d ON d.dish_id = f.dish_id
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
    # Do not expose model labels, strata, scores or derived translations to annotators.
    rng.shuffle(selected)
    return [
        {
            **{field: row[field] for field in ("dish_id", "variant_key", "name_original", "description", "variant_label")},
            "annotator": None,
            "annotated_at": None,
            "guideline_version": None,
            "blind": None,
            "gold": None,
        }
        for row in selected[:300]
    ]


def _declares_blind_review(item: dict) -> bool:
    if item.get("blind") is not True or any(
        not isinstance(item.get(key), str) or not item[key].strip()
        for key in ("annotator", "annotated_at", "guideline_version")
    ):
        return False
    try:
        timestamp = datetime.fromisoformat(item["annotated_at"].replace("Z", "+00:00"))
    except ValueError:
        return False
    return timestamp.tzinfo is not None and not any(
        key.startswith(("protein_", "allergen_", "cert_", "pred_", "predicted_"))
        or key in {"spice_level", "portion_class"}
        for key in item
    )


def evaluate_gold_file(
    conn: sqlite3.Connection,
    gold_path: Path,
    *,
    require_blind: bool = False,
) -> dict:
    """Evaluate a gold annotation worksheet.

    When `require_blind=True` (acceptance mode), rejects any sheet where any row has
    `blind != true`, missing/invalid audit metadata (`annotator`, `annotated_at`,
    `guideline_version`), leaked model prediction columns, or unmatched variants.
    When `require_blind=False`, non-blind sheets are explicitly rejected for acceptance
    and downgraded to `SELF_CHECK_ONLY` (自检一致率) without Precision/Recall/F1.
    """
    gold_items = json.loads(gold_path.read_text(encoding="utf-8"))
    if not isinstance(gold_items, list) or not gold_items:
        raise ValueError("Expected a non-empty annotation list")
    if len({(g["dish_id"], g["variant_key"]) for g in gold_items}) != len(gold_items):
        raise ValueError("Duplicate annotated variants")
    declared = sum(_declares_blind_review(g) for g in gold_items)
    facets = {}
    for r in conn.execute("SELECT * FROM dish_filter_facets"):
        facets[(r["dish_id"], r["variant_key"])] = dict(r)

    # Aggregate protein precision/recall (positive = PRESENT) and allergen positive precision/recall (positive = CONFIRMED_PRESENT | LIKELY_PRESENT)
    def calc_prf(tp: int, fp: int, fn: int) -> dict:
        return {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall": round(tp / (tp + fn), 4) if tp + fn else None,
            "f1": round(2 * tp / (2 * tp + fp + fn), 4) if tp + fp + fn else None,
        }

    prot_counts = {pk: [0, 0, 0] for pk in PROTEIN_KEYS}
    all_counts = {ak: [0, 0, 0] for ak in PEAL_ALLERGENS}
    spice_exact = 0
    portion_exact = 0
    tot_eval = 0

    for g in gold_items:
        gt = g.get("gold")
        if not isinstance(gt, dict) or not all(
            isinstance(gt.get(name), list) for name in ("proteins", "allergens_positive")
        ) or not all(gt.get(name) for name in ("spice_level", "portion_class")):
            raise ValueError("Missing or incomplete gold annotation")
        if set(gt["proteins"]) - set(PROTEIN_KEYS) or set(gt["allergens_positive"]) - set(PEAL_ALLERGENS):
            raise ValueError("Unrecognized gold label")
        f = facets.get((g["dish_id"], g["variant_key"]))
        if not f:
            continue
        tot_eval += 1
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

    report = {
        "evaluated_items": tot_eval,
        "missing_variants": len(gold_items) - tot_eval,
        "blind_review_declarations": declared,
        "independence_verified": False,
        "spice_exact_agreement": round(spice_exact / tot_eval, 4) if tot_eval else None,
        "portion_exact_agreement": round(portion_exact / tot_eval, 4) if tot_eval else None,
    }
    if declared != len(gold_items) or tot_eval != len(gold_items):
        rejection_reason = (
            f"Blind acceptance rejected: {declared}/{len(gold_items)} items declare valid blind=true "
            f"review (annotator, timezone-aware annotated_at, guideline_version, zero prediction columns); "
            f"matched {tot_eval}/{len(gold_items)} variants. Non-blind files only provide 自检一致率."
        )
        if require_blind:
            raise ValueError(rejection_reason)

        def agreement(disagreements: int, labels: int) -> float | None:
            return round(1 - disagreements / (labels * tot_eval), 4) if tot_eval else None

        return {
            **report,
            "evaluation_mode": "SELF_CHECK_ONLY",
            "metric_label": "自检一致率",
            "acceptance_status": "REJECTED",
            "acceptance_passed": False,
            "rejection_reason": rejection_reason,
            "protein_label_agreement": agreement(p_fp + p_fn, len(PROTEIN_KEYS)),
            "allergen_label_agreement": agreement(a_fp + a_fn, len(PEAL_ALLERGENS)),
        }
    return {
        **report,
        "evaluation_mode": "BLIND_REVIEW_DECLARED",
        "metric_label": "盲标评估（待独立性核查）",
        "acceptance_status": "DECLARED_BLIND_PENDING_INDEPENDENCE_AUDIT",
        "acceptance_passed": True,
        "protein_micro": calc_prf(p_tp, p_fp, p_fn),
        "protein_per_label": {pk: calc_prf(*v) for pk, v in prot_counts.items()},
        "allergen_positive_micro": calc_prf(a_tp, a_fp, a_fn),
        "allergen_per_label": {ak: calc_prf(*v) for ak, v in all_counts.items()},
    }


def evaluate_for_acceptance(conn: sqlite3.Connection, gold_path: Path) -> dict:
    """Strict acceptance entrypoint: rejects any gold set where blind != true or metadata is invalid."""
    return evaluate_gold_file(conn, gold_path, require_blind=True)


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=["sample", "evaluate"], default="evaluate")
    parser.add_argument("--gold", type=Path, help="Completed local annotation worksheet")
    parser.add_argument(
        "--allow-self-check",
        action="store_true",
        help="Allow non-blind legacy worksheets to report 自检一致率 (still marked acceptance_status=REJECTED)",
    )
    args = parser.parse_args(argv)
    if args.gold is not None and not args.gold.is_file():
        parser.error("Annotation file does not exist")
    gold_path = args.gold or GOLD_PATH
    if gold_path.resolve() == EVAL_REPORT_PATH.resolve():
        parser.error("The worksheet and report must be different files")
    conn = sqlite3.connect(ANN_SQLITE.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        if args.command == "sample":
            items = sample_stratified_300(conn)
            ENRICH_DIR.mkdir(parents=True, exist_ok=True)
            try:
                with BLIND_PATH.open("x", encoding="utf-8") as out:
                    json.dump(items, out, ensure_ascii=False, indent=2)
            except FileExistsError:
                parser.error(f"Move the existing worksheet first: {BLIND_PATH}")
            print(f"Sampled {len(items)} variants for blind review: {BLIND_PATH}")
        elif gold_path.exists():
            try:
                ev = evaluate_gold_file(conn, gold_path, require_blind=not args.allow_self_check)
            except ValueError as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                return 2
            p10 = verify_10_restaurants_budget(conn)
            out = {"gold_300_eval": ev, "ten_restaurant_price_audit": p10}
            EVAL_REPORT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            p10 = verify_10_restaurants_budget(conn)
            print(json.dumps(p10, ensure_ascii=False, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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
import os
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

ALLOWED_BLIND_ROW_KEYS = frozenset(
    {
        "dish_id",
        "variant_key",
        "name_original",
        "description",
        "variant_label",
        "annotator",
        "annotated_at",
        "guideline_version",
        "blind",
        "gold",
    }
)
ALLOWED_GOLD_KEYS = frozenset({"proteins", "allergens_positive", "spice_level", "portion_class"})
VALID_SPICE_LEVELS = frozenset({"NONE", "MILD", "MEDIUM", "HOT", "UNKNOWN"})
VALID_PORTION_CLASSES = frozenset({"SINGLE", "SHARED_MULTI", "CATERING", "UNKNOWN"})
PROTEIN_PRECISION_THRESHOLD = 0.95
ALLERGEN_RECALL_THRESHOLD = 0.85


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    obj: dict[str, object] = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"Duplicate JSON key detected: {k!r}")
        obj[k] = v
    return obj


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def _current_mining_run_meta(conn: sqlite3.Connection) -> dict[str, str | None]:
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mining_run'"
    ).fetchone()
    if not has_table:
        return {"mining_run_id": None, "rules_version": None}
    row = conn.execute(
        "SELECT mining_run_id, rules_version FROM mining_run ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if not row:
        return {"mining_run_id": None, "rules_version": None}
    return {"mining_run_id": row["mining_run_id"], "rules_version": row["rules_version"]}


def sample_stratified_300(conn: sqlite3.Connection, seed: int = 20261213, target_size: int = 300) -> list[dict]:
    """Deterministically sample up to `target_size` (default 300) `(dish_id, variant_key)` rows
    stratified by `cuisine_group × dish_type`, guaranteeing floor-1 coverage of all non-empty strata
    (when #strata <= target_size) before proportional largest-remainder allocation (Astra B4).
    """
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

    if not rows or target_size <= 0:
        return []

    by_strata: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by_strata[(r["cuisine_group"], r["dish_type"])].append(dict(r))

    rng = random.Random(seed)
    n_target = min(target_size, len(rows))
    strata_keys = sorted(by_strata.keys())
    for sk in strata_keys:
        rng.shuffle(by_strata[sk])

    quotas: dict[tuple[str, str], int] = {sk: 0 for sk in strata_keys}
    if len(strata_keys) <= n_target:
        # Phase 1: floor 1 for EVERY non-empty stratum so small strata are never systematically dropped.
        for sk in strata_keys:
            quotas[sk] = 1
        remaining = n_target - len(strata_keys)
        # Phase 2: largest-remainder proportional allocation on leftover capacity.
        while remaining > 0:
            eligible = [sk for sk in strata_keys if quotas[sk] < len(by_strata[sk])]
            if not eligible:
                break
            cap_total = sum(len(by_strata[sk]) - quotas[sk] for sk in eligible)
            exact = {sk: remaining * (len(by_strata[sk]) - quotas[sk]) / cap_total for sk in eligible}
            added = 0
            for sk in eligible:
                inc = min(int(exact[sk]), len(by_strata[sk]) - quotas[sk])
                quotas[sk] += inc
                added += inc
            remaining -= added
            if remaining <= 0:
                break
            rem_eligible = [sk for sk in strata_keys if quotas[sk] < len(by_strata[sk])]
            if not rem_eligible:
                break
            # Randomized tie-break for equal fractional remainders
            tie_noise = {sk: rng.random() for sk in rem_eligible}
            rem_eligible.sort(
                key=lambda sk: (exact.get(sk, 0.0) - int(exact.get(sk, 0.0)), tie_noise[sk]),
                reverse=True,
            )
            for sk in rem_eligible[:remaining]:
                quotas[sk] += 1
                remaining -= 1
    else:
        # More strata than target_size: sample strata without replacement prioritizing larger strata randomly
        chosen_strata = list(strata_keys)
        rng.shuffle(chosen_strata)
        for sk in chosen_strata[:n_target]:
            quotas[sk] = 1

    selected: list[dict] = []
    used_keys: set[tuple[str, str]] = set()
    for sk in strata_keys:
        for it in by_strata[sk][: quotas[sk]]:
            k = (it["dish_id"], it["variant_key"])
            if k not in used_keys:
                used_keys.add(k)
                selected.append(it)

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
        for row in selected[:n_target]
    ]


def _declares_blind_review(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    # Strict schema allowlist: forbid ANY extra top-level keys (including nested prediction objects,
    # mixed-case keys like Allergen_fish, or derived columns like has_offal/has_conflict/wilson_score).
    if set(item.keys()) - ALLOWED_BLIND_ROW_KEYS:
        return False
    gt = item.get("gold")
    if not isinstance(gt, dict) or set(gt.keys()) != ALLOWED_GOLD_KEYS:
        return False
    if item.get("blind") is not True or any(
        not isinstance(item.get(key), str) or not item[key].strip()
        for key in ("annotator", "annotated_at", "guideline_version")
    ):
        return False
    try:
        timestamp = datetime.fromisoformat(item["annotated_at"].replace("Z", "+00:00"))
    except ValueError:
        return False
    return timestamp.tzinfo is not None


def _validate_row_and_gold(idx: int, item: object) -> tuple[str, str, dict]:
    if not isinstance(item, dict):
        raise ValueError(f"Row {idx}: expected JSON object")
    dish_id = item.get("dish_id")
    variant_key = item.get("variant_key")
    if not isinstance(dish_id, str) or not dish_id.strip():
        raise ValueError(f"Row {idx}: missing or invalid 'dish_id'")
    if not isinstance(variant_key, str) or not variant_key.strip():
        raise ValueError(f"Row {idx}: missing or invalid 'variant_key'")

    gt = item.get("gold")
    if not isinstance(gt, dict):
        raise ValueError(f"Row {idx}: missing or incomplete gold annotation ('gold')")
    for list_field, allowed in (("proteins", set(PROTEIN_KEYS)), ("allergens_positive", set(PEAL_ALLERGENS))):
        vals = gt.get(list_field)
        if not isinstance(vals, list):
            raise ValueError(f"Row {idx}: missing or incomplete gold annotation ('gold.{list_field}')")
        for elem in vals:
            if not isinstance(elem, str) or elem not in allowed:
                raise ValueError(f"Row {idx}: unrecognized gold label in 'gold.{list_field}'")

    spice = gt.get("spice_level")
    if not isinstance(spice, str) or spice not in VALID_SPICE_LEVELS:
        raise ValueError(f"Row {idx}: missing or invalid gold annotation ('gold.spice_level')")
    portion = gt.get("portion_class")
    if not isinstance(portion, str) or portion not in VALID_PORTION_CLASSES:
        raise ValueError(f"Row {idx}: missing or invalid gold annotation ('gold.portion_class')")
    return (dish_id, variant_key, gt)


def evaluate_gold_file(
    conn: sqlite3.Connection,
    gold_path: Path,
    *,
    require_blind: bool = False,
) -> dict:
    """Evaluate a gold annotation worksheet.

    When `require_blind=True` (acceptance mode), rejects any sheet where any row has
    `blind != true`, missing/invalid audit metadata (`annotator`, `annotated_at`,
    `guideline_version`), unexpected top-level or nested keys (prediction leakage),
    duplicate JSON keys, malformed gold labels, or unmatched variants.
    When `require_blind=False`, non-blind sheets are explicitly rejected for acceptance
    and downgraded to `SELF_CHECK_ONLY` (自检一致率) without Precision/Recall/F1.
    """
    try:
        gold_items = json.loads(
            gold_path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in annotation file: {exc.msg}") from exc
    if not isinstance(gold_items, list) or not gold_items:
        raise ValueError("Expected a non-empty annotation list")

    validated_rows: list[tuple[dict, str, str, dict]] = []
    seen_keys: set[tuple[str, str]] = set()
    for idx, g in enumerate(gold_items):
        did, vkey, gt = _validate_row_and_gold(idx, g)
        if (did, vkey) in seen_keys:
            raise ValueError(f"Row {idx}: duplicate annotated variant")
        seen_keys.add((did, vkey))
        validated_rows.append((g, did, vkey, gt))

    declared = sum(_declares_blind_review(g) for g, _, _, _ in validated_rows)
    facets = {}
    for r in conn.execute("SELECT * FROM dish_filter_facets"):
        facets[(r["dish_id"], r["variant_key"])] = dict(r)
    run_meta = _current_mining_run_meta(conn)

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

    for g, did, vkey, gt in validated_rows:
        f = facets.get((did, vkey))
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
        "mining_run_id": run_meta["mining_run_id"],
        "rules_version": run_meta["rules_version"],
        "independence_verified": False,
        "spice_exact_agreement": round(spice_exact / tot_eval, 4) if tot_eval else None,
        "portion_exact_agreement": round(portion_exact / tot_eval, 4) if tot_eval else None,
    }
    if declared != len(gold_items) or tot_eval != len(gold_items):
        rejection_reason = (
            f"Blind acceptance rejected: {declared}/{len(gold_items)} items pass strict blind=true "
            f"schema (annotator, timezone-aware annotated_at, guideline_version, exact worksheet keys); "
            f"matched {tot_eval}/{len(gold_items)} variants. Non-blind files only provide 自检一致率."
        )
        if require_blind:
            raise ValueError(rejection_reason)

        def agreement(disagreements: int, labels: int) -> float | None:
            return round(1 - disagreements / (labels * tot_eval), 4) if tot_eval else None

        return {
            **report,
            "format_valid": False,
            "evaluation_mode": "SELF_CHECK_ONLY",
            "metric_label": "自检一致率",
            "acceptance_status": "REJECTED",
            "acceptance_passed": False,
            "rejection_reason": rejection_reason,
            "protein_label_agreement": agreement(p_fp + p_fn, len(PROTEIN_KEYS)),
            "allergen_label_agreement": agreement(a_fp + a_fn, len(PEAL_ALLERGENS)),
        }

    protein_micro = calc_prf(p_tp, p_fp, p_fn)
    allergen_micro = calc_prf(a_tp, a_fp, a_fn)
    prot_ok = None if protein_micro["precision"] is None else protein_micro["precision"] >= PROTEIN_PRECISION_THRESHOLD
    all_ok = None if allergen_micro["recall"] is None else allergen_micro["recall"] >= ALLERGEN_RECALL_THRESHOLD
    thresholds_all_met = prot_ok is True and all_ok is True
    status = "PENDING_INDEPENDENCE_AUDIT" if thresholds_all_met else "FAILED_THRESHOLDS"

    return {
        **report,
        "format_valid": True,
        "evaluation_mode": "BLIND_REVIEW_DECLARED",
        "metric_label": "盲标评估（待独立性核查）",
        "thresholds_met": {
            "protein_precision_ge_0_95": prot_ok,
            "allergen_recall_ge_0_85": all_ok,
            "all_met": thresholds_all_met,
        },
        "acceptance_status": status,
        # Acceptance stays False until BOTH quantitative thresholds pass AND independent human audit is signed off.
        "acceptance_passed": False,
        "protein_micro": protein_micro,
        "protein_per_label": {pk: calc_prf(*v) for pk, v in prot_counts.items()},
        "allergen_positive_micro": allergen_micro,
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
                      AND p.price_status = 'VALID' AND p.price_condition IN ('STANDARD', 'GUEST')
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
    parser.add_argument("command", nargs="?", choices=["sample", "evaluate", "price-audit"], default="evaluate")
    parser.add_argument("--gold", type=Path, help="Completed local annotation worksheet")
    parser.add_argument("--seed", type=int, default=20261213, help="Deterministic holdout sampling seed (sample command)")
    parser.add_argument("--out", type=Path, help="Output path for newly sampled blind worksheet (sample command)")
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
            items = sample_stratified_300(conn, seed=args.seed)
            out_path = args.out or BLIND_PATH
            out_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with out_path.open("x", encoding="utf-8") as out:
                    json.dump(items, out, ensure_ascii=False, indent=2)
            except FileExistsError:
                parser.error(f"Move the existing worksheet first: {out_path}")
            print(f"Sampled {len(items)} variants for blind review (seed={args.seed}): {out_path}")
            return 0

        if args.command == "price-audit":
            p10 = verify_10_restaurants_budget(conn)
            print(json.dumps(p10, ensure_ascii=False, indent=2))
            return 0 if p10["all_10_match"] else 2

        # evaluate command: missing gold file MUST NOT silently exit 0
        if not gold_path.exists():
            err_msg = f"Missing annotation worksheet: {gold_path}"
            _write_json_atomic(
                EVAL_REPORT_PATH,
                {
                    "gold_300_eval": {
                        "evaluation_mode": "MISSING_GOLD_FILE",
                        "acceptance_status": "REJECTED",
                        "acceptance_passed": False,
                        "rejection_reason": err_msg,
                        **_current_mining_run_meta(conn),
                    }
                },
            )
            print(f"ERROR: {err_msg}", file=sys.stderr)
            return 2

        try:
            ev = evaluate_gold_file(conn, gold_path, require_blind=not args.allow_self_check)
        except ValueError as exc:
            _write_json_atomic(
                EVAL_REPORT_PATH,
                {
                    "gold_300_eval": {
                        "evaluation_mode": "REJECTED",
                        "acceptance_status": "REJECTED",
                        "acceptance_passed": False,
                        "rejection_reason": str(exc),
                        **_current_mining_run_meta(conn),
                    }
                },
            )
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        p10 = verify_10_restaurants_budget(conn)
        out = {"gold_300_eval": ev, "ten_restaurant_price_audit": p10}
        _write_json_atomic(EVAL_REPORT_PATH, out)
        print(json.dumps(out, ensure_ascii=False, indent=2))

        if not p10["all_10_match"]:
            return 2
        if not args.allow_self_check:
            # Strict acceptance exits non-zero if thresholds failed or uncomputable.
            if not (ev.get("thresholds_met") or {}).get("all_met"):
                return 2
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())

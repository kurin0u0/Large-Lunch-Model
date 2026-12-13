"""Comprehensive QA & integrity verification for the Large-Lunch-Model annotated databases & CSV exports."""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sqlite3
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
ANNOTATED_DIR = REPO_ROOT / "data" / "annotated"
SQLITE_PATH = ANNOTATED_DIR / "large_lunch_annotated.sqlite"
MYSQL_PATH = ANNOTATED_DIR / "large_lunch_annotated_mysql.sql"
CSV_DIR = ANNOTATED_DIR / "csv"
CANONICAL_SQLITE = REPO_ROOT / "data" / "exports" / "large_lunch_annotated_canonical.sqlite"


def check(cond: bool, msg: str, failures: list[str]) -> None:
    if cond:
        print(f"  [PASS] {msg}")
    else:
        print(f"  [FAIL] {msg}")
        failures.append(msg)


def main() -> int:
    failures: list[str] = []
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    print("=== 1. Schema & Foreign Key Integrity ===")
    fk = cur.execute("PRAGMA foreign_key_check").fetchall()
    check(len(fk) == 0, f"PRAGMA foreign_key_check clean ({len(fk)} errors)", failures)

    rest_cnt = cur.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
    check(rest_cnt == 99, f"All 99 restaurants present (got {rest_cnt})", failures)

    areas = {r["area_id"]: r["c"] for r in cur.execute("SELECT area_id, COUNT(*) c FROM restaurants GROUP BY area_id")}
    check(
        areas.get("sydney_kingsford") == 57 and areas.get("sydney_kensington") == 42,
        f"Both districts exact counts: kingsford={areas.get('sydney_kingsford')}, kensington={areas.get('sydney_kensington')}",
        failures,
    )

    img_cnt = cur.execute("SELECT COUNT(*) FROM menu_image_cv_annotations").fetchone()[0]
    check(img_cnt == 722, f"All 722 menu images CV-annotated (got {img_cnt})", failures)

    missing_cv = cur.execute(
        "SELECT COUNT(*) FROM menu_image_cv_annotations WHERE notes = 'Missing CV annotation'"
    ).fetchone()[0]
    check(missing_cv == 0, f"Zero images missing CV annotation (got {missing_cv})", failures)

    print("\n=== 2. Data Hygiene & Price Contract Verification ===")
    bad_badges = cur.execute(
        """
        SELECT COUNT(*) FROM delivery_ubereats
        WHERE lower(dish_name_original) LIKE '%most liked%' OR lower(dish_name_original) LIKE 'no. %'
        """
    ).fetchone()[0]
    check(bad_badges == 0, f"Zero bogus 'No. X most liked' rows in delivery_ubereats (got {bad_badges})", failures)

    html_ents = cur.execute(
        """
        SELECT COUNT(*) FROM dishes
        WHERE name_original LIKE '%&amp;%' OR original_category LIKE '%&amp;%'
        """
    ).fetchone()[0]
    check(html_ents == 0, f"Zero unescaped '&amp;' entities in dishes (got {html_ents})", failures)

    u202f = cur.execute(
        "SELECT COUNT(*) FROM restaurants WHERE opening_hours_json LIKE '%\u202f%'"
    ).fetchone()[0]
    check(u202f == 0, f"Zero U+202F narrow spaces remaining in opening_hours_json (got {u202f})", failures)

    dot_price = cur.execute(
        "SELECT COUNT(*) FROM restaurants WHERE price_level LIKE '·%'"
    ).fetchone()[0]
    check(dot_price == 0, f"Zero leading middle-dot in price_level (got {dot_price})", failures)

    # Validate every non-null base_price is a valid 2-decimal non-negative AUD string
    bad_prices = 0
    zero_valid = 0
    price_re = re.compile(r"^\d+\.\d{2}$")
    for r in cur.execute("SELECT base_price, price_status FROM prices"):
        bp = r["base_price"]
        ps = r["price_status"]
        if bp is not None:
            if not price_re.match(bp):
                bad_prices += 1
            else:
                try:
                    v = Decimal(bp)
                    if v < 0:
                        bad_prices += 1
                    if v == Decimal("0.00") and ps == "VALID":
                        zero_valid += 1
                except InvalidOperation:
                    bad_prices += 1
        else:
            if ps == "VALID":
                bad_prices += 1
    check(bad_prices == 0, f"All price formats strictly DECIMAL(12,2) / NULL consistent (bad={bad_prices})", failures)
    check(zero_valid == 0, f"Zero $0.00 rows wrongly marked VALID (got {zero_valid})", failures)

    null_dtype = cur.execute("SELECT COUNT(*) FROM dishes WHERE dish_type IS NULL OR dish_type = ''").fetchone()[0]
    check(null_dtype == 0, f"100% of dishes have standardized dish_type (nulls={null_dtype})", failures)

    print("\n=== 3. Channel Table Consistency ===")
    ue_cnt = cur.execute("SELECT COUNT(*) FROM delivery_ubereats").fetchone()[0]
    ue_prices = cur.execute("SELECT COUNT(*) FROM prices WHERE source_channel='UBER_EATS'").fetchone()[0]
    check(ue_cnt == ue_prices and ue_cnt > 3700, f"delivery_ubereats ({ue_cnt}) matches UBER_EATS prices ({ue_prices})", failures)

    gm_cnt = cur.execute("SELECT COUNT(*) FROM dine_in_google_maps").fetchone()[0]
    gm_prices = cur.execute("SELECT COUNT(*) FROM prices WHERE source_channel='GOOGLE_MAPS'").fetchone()[0]
    check(gm_cnt == gm_prices and gm_cnt > 5000, f"dine_in_google_maps ({gm_cnt}) matches GOOGLE_MAPS prices ({gm_prices})", failures)

    gm_priced = cur.execute("SELECT COUNT(*) FROM dine_in_google_maps WHERE price_status='VALID'").fetchone()[0]
    check(gm_priced > 4500, f"Google Maps dine-in priced dishes extracted via CV/OCR = {gm_priced}", failures)

    print("\n=== 4. CSV & MySQL & Canonical Export Verification ===")
    tables = [
        "dish_type_taxonomy",
        "restaurants",
        "menu_image_cv_annotations",
        "dishes",
        "prices",
        "delivery_ubereats",
        "dine_in_google_maps",
    ]
    v4_tables = [
        "channel_fee_observation",
        "mining_run",
        "item_attribute_evidence",
        "dish_filter_facets",
        "restaurant_profile",
        "restaurant_review_features",
    ]
    existing_tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    has_v4 = all(t in existing_tables for t in v4_tables)
    if has_v4:
        tables = tables + v4_tables

    # P0-1: Report V3 -> V1 canonical mapping completeness
    d_tot = cur.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    d_can = cur.execute("SELECT COUNT(*) FROM dishes WHERE canonical_menu_item_id IS NOT NULL").fetchone()[0]
    p_tot = cur.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
    p_can = cur.execute("SELECT COUNT(*) FROM prices WHERE canonical_offer_version_id IS NOT NULL").fetchone()[0]
    check(d_can > 4000 and p_can > 4000, f"P0-1 V3->V1 mapping coverage: dishes={d_can}/{d_tot} ({d_can/d_tot*100:.1f}%), prices={p_can}/{p_tot} ({p_can/p_tot*100:.1f}%)", failures)

    if has_v4:
        mig_cnt = cur.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
        check(mig_cnt >= 1, f"P0-7 schema_migrations checksum ledger populated ({mig_cnt} version(s))", failures)
        has_v5_mig = cur.execute(
            "SELECT COUNT(*) FROM schema_migrations WHERE version = 'V5__catalog_releases_and_strict_verification'"
        ).fetchone()[0]
        check(has_v5_mig == 1, f"V5 schema_migrations entry present (got {has_v5_mig})", failures)
        check("facet_verification" in existing_tables, "V5 facet_verification table present in SQLite", failures)
        prices_ddl = (
            cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='prices'").fetchone()[0] or ""
        )
        check(
            "DEFAULT 'UNKNOWN'" in prices_ddl and "CHECK" in prices_ddl.upper(),
            "V5 SQLite prices.price_condition has DEFAULT 'UNKNOWN' and CHECK constraint",
            failures,
        )
        bad_abs = cur.execute(
            """
            SELECT COUNT(*) FROM item_attribute_evidence
            WHERE attr_key LIKE 'allergen_%' AND attr_value = 'CONFIRMED_ABSENT'
              AND evidence_type NOT IN ('MENU_LABEL', 'HUMAN')
            """
        ).fetchone()[0]
        check(bad_abs == 0, f"V4 Guard invariant: 0 unverified CONFIRMED_ABSENT allergens (got {bad_abs})", failures)
        bad_cert = cur.execute(
            """
            SELECT COUNT(*) FROM item_attribute_evidence
            WHERE attr_key IN ('cert_vegetarian', 'cert_vegan', 'cert_halal', 'cert_gluten_free')
              AND attr_value = 'CONFIRMED_PRESENT'
              AND evidence_type NOT IN ('MENU_LABEL', 'HUMAN')
            """
        ).fetchone()[0]
        check(bad_cert == 0, f"V4 Guard invariant: 0 unverified strict dietary certs (got {bad_cert})", failures)

    for tbl in tables:
        db_n = cur.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
        csv_fp = CSV_DIR / f"{tbl}.csv"
        check(csv_fp.exists(), f"CSV exists: {csv_fp.name}", failures)
        if csv_fp.exists():
            with csv_fp.open("r", encoding="utf-8-sig", newline="") as f:
                csv_n = sum(1 for _ in csv.reader(f)) - 1
            check(csv_n == db_n, f"CSV row count matches SQLite for {tbl}: {csv_n} == {db_n}", failures)

    check(MYSQL_PATH.exists() and MYSQL_PATH.stat().st_size > 1_000_000, f"MySQL SQL dump generated ({MYSQL_PATH.stat().st_size if MYSQL_PATH.exists() else 0:,} bytes)", failures)
    if MYSQL_PATH.exists():
        mysql_head = MYSQL_PATH.read_text(encoding="utf-8", errors="ignore")[:30000]
        check(
            "DEFAULT 'UNKNOWN'" in mysql_head
            and "chk_prices_condition" in mysql_head
            and "CREATE TABLE IF NOT EXISTS facet_verification" in mysql_head,
            "MySQL SQL dump contains standalone V5 safety parity DDL (DEFAULT 'UNKNOWN', CHECK, facet_verification)",
            failures,
        )
    check(CANONICAL_SQLITE.exists() and CANONICAL_SQLITE.stat().st_size > 10_000_000, f"Enriched canonical SQLite generated ({CANONICAL_SQLITE.stat().st_size if CANONICAL_SQLITE.exists() else 0:,} bytes)", failures)

    if CANONICAL_SQLITE.exists():
        ccan = sqlite3.connect(CANONICAL_SQLITE)
        can_tables = {r[0] for r in ccan.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check(
            all(t in can_tables for t in tables + ["branch", "offer", "menu_image", "merchant_review"]),
            f"Canonical DB contains all V1+V2+V3{'+V4' if has_v4 else ''} tables ({len(can_tables)} tables)",
            failures,
        )
        ccan.close()

    print("\n=== 5. Highlights & Sample Price Comparisons ===")
    for r in cur.execute("SELECT * FROM v_area_summary"):
        print("  AREA:", dict(r))

    print("\n  Top 10 Dine-in vs Uber Eats price comparisons:")
    for r in cur.execute("SELECT * FROM v_price_comparison_dinein_vs_delivery ORDER BY ABS(delivery_markup_aud) DESC LIMIT 10"):
        print(f"    [{r['area_id']}] {r['restaurant_name']} | {r['dish_name']} ({r['dish_type_zh']}): Dine-in ${r['dine_in_min_aud']:.2f} vs UberEats ${r['ubereats_min_aud']:.2f} (diff {r['delivery_markup_aud']:+.2f})")

    conn.close()
    print(f"\nTOTAL FAILURES: {len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

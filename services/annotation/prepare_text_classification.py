"""Prepare cleaned text dish classification batches for ambiguous Uber Eats & Google Maps Highlights items,
plus cuisine enrichment jobs for branches missing cuisine_tags_json."""

from __future__ import annotations

import html
import json
from pathlib import Path
import re
import sqlite3
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.annotation.rule_classifier import classify_dish_rule, GENERIC_CATEGORIES

SQLITE_PATH = REPO_ROOT / "data" / "exports" / "large_lunch_local.sqlite"
OUT_TEXT_JOBS = REPO_ROOT / "data" / "annotated" / "prescan" / "text_classify_jobs.json"
OUT_CUISINE_JOBS = REPO_ROOT / "data" / "annotated" / "prescan" / "cuisine_enrich_jobs.json"


def main() -> None:
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 1. Ambiguous / low-confidence Uber Eats + Google Maps Highlights items
    rows = cur.execute(
        """
        SELECT o.offer_id, o.channel, b.name_original AS branch_name, b.cuisine_tags_json,
               mi.menu_item_id, mi.name_original, mir.category_name, mir.description
        FROM offer o
        JOIN branch b ON b.branch_id = o.branch_id
        JOIN menu_item mi ON mi.menu_item_id = o.menu_item_id
        JOIN menu_item_revision mir ON mir.menu_item_revision_id = mi.current_revision_id
        ORDER BY o.channel, b.name_original, mi.name_original
        """
    ).fetchall()

    need_llm: list[dict] = []
    seen_ids: set[str] = set()
    for r in rows:
        name = html.unescape(r["name_original"] or "").strip()
        if re.match(r"^(?:no\.\s*\d+|#\d+)\s+most\s+liked$", name, re.I):
            continue
        cat = html.unescape(r["category_name"] or "").strip() if r["category_name"] else None
        desc = html.unescape(r["description"] or "").strip() if r["description"] else None
        dt, conf = classify_dish_rule(name, cat, desc)
        # Also verify items whose rule only matched via description or fell into OTHER
        if conf < 0.85:
            mid = r["menu_item_id"]
            if mid in seen_ids:
                continue
            seen_ids.add(mid)
            need_llm.append(
                {
                    "menu_item_id": mid,
                    "channel": r["channel"],
                    "restaurant": r["branch_name"],
                    "cuisine": json.loads(r["cuisine_tags_json"]) if r["cuisine_tags_json"] else [],
                    "name": name,
                    "category": cat,
                    "description": (desc or "")[:160] or None,
                    "rule_guess": dt,
                }
            )

    batch_size = 55
    batches = [
        {"batch_id": f"text_cls_{i // batch_size + 1:02d}", "items": need_llm[i : i + batch_size]}
        for i in range(0, len(need_llm), batch_size)
    ]
    OUT_TEXT_JOBS.write_text(json.dumps(batches, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared {len(batches)} text classification batches covering {len(need_llm)} ambiguous items.")

    # 2. Branches missing cuisine_tags_json (plus all branches for consistent primary_cuisine)
    branches = cur.execute(
        """
        SELECT b.branch_id, b.area_id, b.name_original, b.venue_type, b.cuisine_tags_json, b.website_url
        FROM branch b
        ORDER BY b.area_id, b.name_original
        """
    ).fetchall()
    cuisine_jobs = []
    for b in branches:
        tags = json.loads(b["cuisine_tags_json"]) if b["cuisine_tags_json"] else []
        if tags:
            continue
        sample_items = [
            x[0]
            for x in cur.execute(
                """
                SELECT DISTINCT mi.name_original FROM offer o
                JOIN menu_item mi ON mi.menu_item_id=o.menu_item_id
                WHERE o.branch_id=? LIMIT 15
                """,
                (b["branch_id"],),
            )
        ]
        sample_reviews = [
            (x[0] or "")[:180]
            for x in cur.execute(
                "SELECT review_text FROM merchant_review WHERE branch_id=? AND review_text IS NOT NULL LIMIT 4",
                (b["branch_id"],),
            )
        ]
        cuisine_jobs.append(
            {
                "branch_id": b["branch_id"],
                "area_id": b["area_id"],
                "name_original": b["name_original"],
                "venue_type": b["venue_type"],
                "website_url": b["website_url"],
                "sample_items": sample_items,
                "sample_reviews": sample_reviews,
            }
        )
    OUT_CUISINE_JOBS.write_text(json.dumps(cuisine_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared cuisine enrichment list for {len(cuisine_jobs)} branches missing cuisine_tags.")


if __name__ == "__main__":
    main()

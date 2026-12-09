"""Build the fully annotated Large-Lunch-Model relational database (SQLite + MySQL 8.0+ SQL + CSVs)
and an enriched canonical V1+V2+V3 database from scraped sources + multimodal CV annotations."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.annotation.rule_classifier import GENERIC_CATEGORIES, classify_dish_rule
from services.annotation.schema import MYSQL_DDL, SQLITE_DDL
from services.annotation.taxonomy import (
    DISH_TYPE_MAP,
    DISH_TYPES,
    IMAGE_CATEGORIES,
    clean_price_level,
    clean_text,
    normalize_dish_type,
    normalize_name_key,
    parse_clean_price,
    split_bilingual_name,
    stable_id,
)

CANONICAL_SQLITE_IN = REPO_ROOT / "data" / "exports" / "large_lunch_local.sqlite"
ANNOTATED_DIR = REPO_ROOT / "data" / "annotated"
CV_OUT_DIR = ANNOTATED_DIR / "cv_jobs_out"
OCR_PRESCAN_PATH = ANNOTATED_DIR / "prescan" / "ocr_results.json"
TEXT_CLS_PATH = ANNOTATED_DIR / "text_classifications.json"
CUISINE_ENRICH_PATH = ANNOTATED_DIR / "cuisine_enrichment.json"

OUT_SQLITE = ANNOTATED_DIR / "large_lunch_annotated.sqlite"
OUT_MYSQL = ANNOTATED_DIR / "large_lunch_annotated_mysql.sql"
OUT_CSV_DIR = ANNOTATED_DIR / "csv"
OUT_CANONICAL_SQLITE = REPO_ROOT / "data" / "exports" / "large_lunch_annotated_canonical.sqlite"
OUT_CANONICAL_MYSQL = REPO_ROOT / "data" / "exports" / "large_lunch_annotated_canonical_mysql.sql"
OUT_AUDIT_JSON = ANNOTATED_DIR / "build_audit_report.json"

BADGE_NAME_RE = re.compile(r"^(?:no\.\s*\d+|#\d+)\s+most\s+liked$", re.IGNORECASE)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def uber_img_hash(url: str | None) -> str:
    if not url:
        return ""
    parts = url.strip().split("/")
    return parts[-2] if len(parts) >= 2 else url


def normalize_variant_key(variant_label: str | None) -> str:
    if not variant_label:
        return "REGULAR"
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", variant_label.strip().upper()).strip("_")
    return (s[:80] if s else "REGULAR")


def clean_opening_hours(raw_json: str | None) -> str | None:
    if not raw_json:
        return None
    try:
        obj = json.loads(raw_json)
    except Exception:
        return clean_text(raw_json)
    if isinstance(obj, dict):
        cleaned = {clean_text(str(k)) or str(k): clean_text(str(v)) or str(v) for k, v in obj.items()}
        return json.dumps(cleaned, ensure_ascii=False)
    if isinstance(obj, list):
        cleaned = [clean_text(str(v)) or str(v) for v in obj]
        return json.dumps(cleaned, ensure_ascii=False)
    return clean_text(raw_json)


def sql_escape(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    # Convert ISO UTC timestamp 'YYYY-MM-DDTHH:MM:SS.ffffffZ' to MySQL DATETIME(6) 'YYYY-MM-DD HH:MM:SS.ffffff'
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$", s):
        s = s.replace("T", " ").rstrip("Z")
    s = (
        s.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\0", "")
    )
    return f"'{s}'"


def export_mysql_dump(conn: sqlite3.Connection, out_path: Path, ddl: str, tables: list[str]) -> None:
    lines: list[str] = [ddl.strip(), "", "SET FOREIGN_KEY_CHECKS = 0;", "SET NAMES utf8mb4;", ""]
    cur = conn.cursor()
    for tbl in tables:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
        rows = cur.execute(f'SELECT * FROM "{tbl}"').fetchall()
        lines.append(f"-- Table: {tbl} ({len(rows)} rows)")
        if not rows:
            continue
        col_list = ", ".join(f"`{c}`" for c in cols)
        batch_size = 100
        for i in range(0, len(rows), batch_size):
            chunk = rows[i : i + batch_size]
            vals_sql = []
            for row in chunk:
                vals_sql.append("(" + ", ".join(sql_escape(v) for v in row) + ")")
            lines.append(f"INSERT IGNORE INTO `{tbl}` ({col_list}) VALUES\n" + ",\n".join(vals_sql) + ";")
        lines.append("")
    lines.append("SET FOREIGN_KEY_CHECKS = 1;")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_csvs(conn: sqlite3.Connection, out_dir: Path, tables: list[str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cur = conn.cursor()
    for tbl in tables:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
        rows = cur.execute(f'SELECT * FROM "{tbl}"').fetchall()
        fp = out_dir / f"{tbl}.csv"
        with fp.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(cols)
            writer.writerows(rows)


def main() -> None:
    now_iso = utc_now_iso()
    src = sqlite3.connect(CANONICAL_SQLITE_IN)
    src.row_factory = sqlite3.Row
    scur = src.cursor()

    # Load auxiliary annotation JSONs
    ocr_by_img: dict[str, dict] = {}
    if OCR_PRESCAN_PATH.exists():
        for rec in json.loads(OCR_PRESCAN_PATH.read_text(encoding="utf-8")):
            ocr_by_img[rec["menu_image_id"]] = rec

    text_cls_map: dict[str, dict] = {}
    if TEXT_CLS_PATH.exists():
        text_cls_map = json.loads(TEXT_CLS_PATH.read_text(encoding="utf-8"))

    cuisine_enrich_map: dict[str, dict] = {}
    if CUISINE_ENRICH_PATH.exists():
        cuisine_enrich_map = json.loads(CUISINE_ENRICH_PATH.read_text(encoding="utf-8"))

    # Load all CV job outputs
    cv_img_map: dict[str, dict] = {}
    cv_dishes_by_branch: dict[str, list[dict]] = defaultdict(list)
    cv_cuisines_by_branch: dict[str, list[str]] = defaultdict(list)
    cv_files = sorted(CV_OUT_DIR.glob("*.json")) if CV_OUT_DIR.exists() else []
    for fp in cv_files:
        payload = json.loads(fp.read_text(encoding="utf-8"))
        bid = payload["branch_id"]
        res = payload.get("result") or {}
        for c in res.get("inferred_cuisine_tags") or []:
            if c and c.strip() and c.strip() not in cv_cuisines_by_branch[bid]:
                cv_cuisines_by_branch[bid].append(c.strip())
        for im in res.get("images") or []:
            cv_img_map[im["menu_image_id"]] = im
        for d in res.get("extracted_dishes") or []:
            cv_dishes_by_branch[bid].append(d)

    # Create fresh annotated SQLite DB
    OUT_SQLITE.parent.mkdir(parents=True, exist_ok=True)
    if OUT_SQLITE.exists():
        OUT_SQLITE.unlink()
    dst = sqlite3.connect(OUT_SQLITE)
    dst.executescript(SQLITE_DDL)
    dcur = dst.cursor()

    # 1. Populate dish_type_taxonomy
    for dt in DISH_TYPES:
        dcur.execute(
            "INSERT INTO dish_type_taxonomy (dish_type, dish_type_zh, dish_type_en, description) VALUES (?, ?, ?, ?)",
            (dt.code, dt.zh, dt.en, dt.description),
        )

    # Pre-fetch ratings & external mappings from canonical DB
    gmaps_ratings = {
        r["branch_id"]: dict(r)
        for r in scur.execute(
            "SELECT branch_id, rating_score, rating_count FROM branch_rating WHERE channel='GOOGLE_MAPS' AND is_current=1"
        )
    }
    ue_ratings = {
        r["branch_id"]: dict(r)
        for r in scur.execute(
            "SELECT branch_id, rating_score, delivery_fee_text FROM branch_rating WHERE channel='UBER_EATS' AND is_current=1"
        )
    }
    ue_urls = {
        r["internal_entity_id"]: r["external_url"]
        for r in scur.execute(
            "SELECT internal_entity_id, external_url FROM external_mapping WHERE provider='UBER_EATS' AND internal_entity_type='BRANCH'"
        )
    }

    # 2. Populate restaurants (all 99 branches)
    branches = scur.execute("SELECT * FROM branch ORDER BY area_id, name_original").fetchall()
    branch_meta: dict[str, dict] = {}
    for b in branches:
        bid = b["branch_id"]
        name_orig = html.unescape(b["name_original"] or "").strip()
        name_zh, name_en = split_bilingual_name(name_orig)
        existing_tags = json.loads(b["cuisine_tags_json"]) if b["cuisine_tags_json"] else []
        merged_tags: list[str] = []
        for t in existing_tags:
            if t and t not in merged_tags:
                merged_tags.append(t)
        # Enrich from LLM cuisine_enrichment or CV inferred cuisines if missing
        enrich = cuisine_enrich_map.get(bid) or {}
        if not merged_tags:
            for t in enrich.get("cuisine_tags") or []:
                if t and t not in merged_tags:
                    merged_tags.append(t)
            for t in cv_cuisines_by_branch.get(bid) or []:
                if t and t not in merged_tags:
                    merged_tags.append(t)
        primary_cuisine = enrich.get("primary_cuisine") or (merged_tags[0] if merged_tags else "Mixed/Other")

        gm_r = gmaps_ratings.get(bid) or {}
        ue_r = ue_ratings.get(bid) or {}

        dcur.execute(
            """
            INSERT INTO restaurants (
                restaurant_id, canonical_restaurant_id, name_original, name_zh, name_en,
                area_id, suburb, state, postcode, address_full, latitude, longitude,
                venue_type, primary_cuisine, cuisine_tags_json, phone, website_url,
                google_maps_url, ubereats_url, opening_hours_json, price_level,
                dine_in_status, delivery_status, pickup_status,
                gmaps_rating, gmaps_rating_count, ubereats_rating, ubereats_delivery_fee_text,
                workflow_state, observed_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bid,
                b["restaurant_id"],
                name_orig,
                name_zh,
                name_en,
                b["area_id"],
                b["suburb"],
                b["state"],
                b["postcode"],
                clean_text(b["address_full"]),
                b["latitude"],
                b["longitude"],
                b["venue_type"],
                primary_cuisine,
                json.dumps(merged_tags, ensure_ascii=False) if merged_tags else None,
                clean_text(b["phone"]),
                b["website_url"],
                b["google_maps_url"],
                ue_urls.get(bid),
                clean_opening_hours(b["opening_hours_json"]),
                clean_price_level(b["price_level"]),
                b["dine_in_status"],
                b["delivery_status"],
                b["pickup_status"],
                gm_r.get("rating_score"),
                gm_r.get("rating_count"),
                ue_r.get("rating_score"),
                clean_text(ue_r.get("delivery_fee_text")),
                b["workflow_state"],
                b["observed_at"],
                b["created_at"],
                now_iso,
            ),
        )
        branch_meta[bid] = {
            "area_id": b["area_id"],
            "suburb": b["suburb"],
            "name_original": name_orig,
            "ubereats_url": ue_urls.get(bid),
            "observed_at": b["observed_at"],
        }

    # 3. Populate menu_image_cv_annotations (all 722 images)
    img_rows = scur.execute(
        """
        SELECT mi.*, b.area_id, b.name_original AS branch_name
        FROM menu_image mi
        JOIN branch b ON b.branch_id = mi.branch_id
        ORDER BY mi.branch_id, mi.sort_order
        """
    ).fetchall()

    dish_count_by_img = Counter()
    for bid, dlist in cv_dishes_by_branch.items():
        for d in dlist:
            mid = d.get("source_menu_image_id")
            if mid:
                dish_count_by_img[mid] += 1

    img_rel_path_by_id: dict[str, str] = {}
    img_obs_by_id: dict[str, str] = {}
    img_cat_by_id: dict[str, str] = {}
    missing_cv_imgs = 0
    for im in img_rows:
        mid = im["menu_image_id"]
        img_rel_path_by_id[mid] = im["local_rel_path"]
        img_obs_by_id[mid] = im["observed_at"]
        cv = cv_img_map.get(mid)
        ocr = ocr_by_img.get(mid) or {}
        if cv:
            cat = cv.get("image_category") or "OTHER"
            if cat not in IMAGE_CATEGORIES:
                cat = "OTHER"
            is_menu = 1 if cat in ("MENU_PRICE_LIST", "MENU_NO_PRICE") else 0
            has_prices = 1 if cv.get("has_prices") else 0
            det_types = [normalize_dish_type(t) for t in (cv.get("detected_dish_types") or [])]
            det_types = list(dict.fromkeys(det_types))
            summary = clean_text(cv.get("visual_summary"))
            ocr_q = cv.get("ocr_quality") or "N_A"
            notes = clean_text(cv.get("notes"))
        else:
            missing_cv_imgs += 1
            cat = "OTHER"
            is_menu = 0
            has_prices = 0
            det_types = []
            summary = None
            ocr_q = "N_A"
            notes = "Missing CV annotation"

        img_cat_by_id[mid] = cat
        dcur.execute(
            """
            INSERT INTO menu_image_cv_annotations (
                menu_image_id, restaurant_id, area_id, restaurant_name,
                local_rel_path, object_key, width_px, height_px, sort_order,
                image_category, is_menu_page, has_prices, detected_dish_types_json,
                visual_summary, extracted_dish_count, ocr_quality,
                prescan_line_count, prescan_price_tokens, notes, annotated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mid,
                im["branch_id"],
                im["area_id"],
                html.unescape(im["branch_name"] or "").strip(),
                im["local_rel_path"],
                im["object_key"],
                im["width_px"],
                im["height_px"],
                im["sort_order"],
                cat,
                is_menu,
                has_prices,
                json.dumps(det_types, ensure_ascii=False),
                summary,
                dish_count_by_img.get(mid, 0),
                ocr_q,
                ocr.get("line_count"),
                ocr.get("price_token_count"),
                notes,
                now_iso,
            ),
        )

    # Helper to register/merge canonical dish row inside `dishes`
    # Keyed by (restaurant_id, normalized_name_key) -> dish dict
    dishes_registry: dict[tuple[str, str], dict] = {}
    # Secondary lookup by (restaurant_id, zh_or_en_key) to link bilingual cross-channel matches
    dishes_alias_index: dict[tuple[str, str], tuple[str, str]] = {}

    def upsert_dish_entity(
        *,
        restaurant_id: str,
        area_id: str,
        name_original: str,
        name_zh: str | None,
        name_en: str | None,
        dish_type: str,
        original_category: str | None,
        description: str | None,
        dietary_tags: list[str] | None,
        channel: str,  # UBER_EATS | GOOGLE_MAPS
        cv_annotated: int,
        extraction_method: str,
        canonical_menu_item_id: str | None = None,
        source_menu_image_id: str | None = None,
        image_url: str | None = None,
    ) -> str:
        nkey = normalize_name_key(name_original) or name_original.lower().strip()
        reg_key = (restaurant_id, nkey)

        # Try matching via zh or en alias within same restaurant for cross-channel unification
        if reg_key not in dishes_registry:
            for alt in (name_en, name_zh):
                if alt:
                    ak = normalize_name_key(alt)
                    if ak and (restaurant_id, ak) in dishes_alias_index:
                        reg_key = dishes_alias_index[(restaurant_id, ak)]
                        break

        dtype = normalize_dish_type(dish_type)
        if reg_key not in dishes_registry:
            did = stable_id("dish", restaurant_id, reg_key[1])
            entry = {
                "dish_id": did,
                "restaurant_id": restaurant_id,
                "area_id": area_id,
                "name_original": name_original,
                "name_zh": name_zh,
                "name_en": name_en,
                "normalized_name_key": reg_key[1],
                "dish_type": dtype,
                "dish_type_zh": DISH_TYPE_MAP[dtype].zh,
                "original_category": original_category,
                "description": description,
                "dietary_tags": list(dict.fromkeys(dietary_tags or [])),
                "channels": {channel},
                "cv_annotated": cv_annotated,
                "extraction_method": extraction_method,
                "canonical_menu_item_id": canonical_menu_item_id,
                "source_menu_image_id": source_menu_image_id,
                "image_url": image_url,
            }
            dishes_registry[reg_key] = entry
            dishes_alias_index[(restaurant_id, nkey)] = reg_key
            for alt in (name_en, name_zh):
                if alt:
                    ak = normalize_name_key(alt)
                    if ak:
                        dishes_alias_index.setdefault((restaurant_id, ak), reg_key)
            return did

        entry = dishes_registry[reg_key]
        entry["channels"].add(channel)
        if not entry["name_zh"] and name_zh:
            entry["name_zh"] = name_zh
        if not entry["name_en"] and name_en:
            entry["name_en"] = name_en
        if entry["dish_type"] == "OTHER" and dtype != "OTHER":
            entry["dish_type"] = dtype
            entry["dish_type_zh"] = DISH_TYPE_MAP[dtype].zh
        if (not entry["original_category"] or entry["original_category"].lower() in GENERIC_CATEGORIES) and (
            original_category and original_category.lower() not in GENERIC_CATEGORIES
        ):
            entry["original_category"] = original_category
        if description and (not entry["description"] or len(description) > len(entry["description"])):
            entry["description"] = description
        if dietary_tags:
            for t in dietary_tags:
                if t not in entry["dietary_tags"]:
                    entry["dietary_tags"].append(t)
        if cv_annotated:
            entry["cv_annotated"] = 1
        if len(entry["channels"]) > 1:
            entry["extraction_method"] = "MERGED"
        if not entry["canonical_menu_item_id"] and canonical_menu_item_id:
            entry["canonical_menu_item_id"] = canonical_menu_item_id
        if not entry["source_menu_image_id"] and source_menu_image_id:
            entry["source_menu_image_id"] = source_menu_image_id
        if not entry["image_url"] and image_url:
            entry["image_url"] = image_url
        return entry["dish_id"]

    audit = {
        "ue_raw_rows": 0,
        "ue_badge_rows_resolved": 0,
        "ue_badge_rows_dropped_unmatched": 0,
        "ue_category_dups_merged": 0,
        "ue_final_rows": 0,
        "ue_zero_price_rows": 0,
        "gm_cv_raw_dishes": 0,
        "gm_cv_dedup_merged": 0,
        "gm_highlights_raw": 0,
        "gm_highlights_enriched_ocr": 0,
        "gm_highlights_added_standalone": 0,
        "gm_dish_photo_cv_added": 0,
        "gm_final_rows": 0,
        "gm_priced_rows": 0,
        "missing_cv_imgs": missing_cv_imgs,
    }

    # 4. Process UBER_EATS (外卖表) with cleaning & deduplication
    ue_raw = scur.execute(
        """
        SELECT o.offer_id, o.branch_id, o.variant_key, o.variant_label, o.external_item_id,
               mi.menu_item_id, mi.name_original,
               mir.category_name, mir.description, mir.image_url,
               ov.offer_version_id, ov.base_price, ov.currency, ov.tax_status, ov.delivery_fee, ov.observed_at,
               ir.thumbs_up_pct, ir.rating_count, ir.popularity_badge
        FROM offer o
        JOIN menu_item mi ON mi.menu_item_id = o.menu_item_id
        JOIN menu_item_revision mir ON mir.menu_item_revision_id = mi.current_revision_id
        JOIN offer_version ov ON ov.offer_version_id = o.current_offer_version_id
        LEFT JOIN menu_item_rating ir
          ON ir.menu_item_id = mi.menu_item_id AND ir.channel = 'UBER_EATS' AND ir.is_current = 1
        WHERE o.channel = 'UBER_EATS'
        ORDER BY o.branch_id, mi.name_original
        """
    ).fetchall()
    audit["ue_raw_rows"] = len(ue_raw)

    # Separate normal UE items from "No. X most liked" badge-as-name artifacts
    normal_ue: list[dict] = []
    badge_ue: list[dict] = []
    for r in ue_raw:
        d = dict(r)
        d["name_clean"] = html.unescape(d["name_original"] or "").strip()
        d["cat_clean"] = html.unescape(d["category_name"] or "").strip() if d["category_name"] else None
        d["desc_clean"] = html.unescape(d["description"] or "").strip() if d["description"] else None
        if BADGE_NAME_RE.match(d["name_clean"]):
            badge_ue.append(d)
        else:
            normal_ue.append(d)

    # Index normal UE items by (branch_id, lower(name)) and (branch_id, uber_img_hash) to absorb badges
    ue_by_name: dict[tuple[str, str], list[dict]] = defaultdict(list)
    ue_by_img: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for it in normal_ue:
        ue_by_name[(it["branch_id"], it["name_clean"].lower())].append(it)
        ih = uber_img_hash(it["image_url"])
        if ih:
            ue_by_img[(it["branch_id"], ih)].append(it)

    for b_it in badge_ue:
        badge_label = b_it["name_clean"].replace("No. ", "#")
        targets = None
        if b_it["desc_clean"]:
            targets = ue_by_name.get((b_it["branch_id"], b_it["desc_clean"].lower()))
        if not targets and b_it["image_url"]:
            targets = ue_by_img.get((b_it["branch_id"], uber_img_hash(b_it["image_url"])))
        if targets:
            audit["ue_badge_rows_resolved"] += 1
            for t in targets:
                if not t["popularity_badge"]:
                    t["popularity_badge"] = badge_label
                if b_it["thumbs_up_pct"] and not t["thumbs_up_pct"]:
                    t["thumbs_up_pct"] = b_it["thumbs_up_pct"]
                if b_it["rating_count"] and not t["rating_count"]:
                    t["rating_count"] = b_it["rating_count"]
        else:
            audit["ue_badge_rows_dropped_unmatched"] += 1

    # Deduplicate same (branch_id, lower(name), base_price, variant_key) repeated across Picked for you / Featured items
    ue_dedup: dict[tuple[str, str, str, str], dict] = {}
    for it in normal_ue:
        price_str = parse_clean_price(it["base_price"])
        vkey = it["variant_key"] or "REGULAR"
        dkey = (it["branch_id"], it["name_clean"].lower(), price_str or "", vkey)
        if dkey not in ue_dedup:
            ue_dedup[dkey] = it
        else:
            audit["ue_category_dups_merged"] += 1
            cur_it = ue_dedup[dkey]
            # Prefer non-generic category
            cur_cat_gen = not cur_it["cat_clean"] or cur_it["cat_clean"].lower() in GENERIC_CATEGORIES
            new_cat_gen = not it["cat_clean"] or it["cat_clean"].lower() in GENERIC_CATEGORIES
            if cur_cat_gen and not new_cat_gen:
                cur_it["cat_clean"] = it["cat_clean"]
            if it["desc_clean"] and (not cur_it["desc_clean"] or len(it["desc_clean"]) > len(cur_it["desc_clean"])):
                cur_it["desc_clean"] = it["desc_clean"]
            if not cur_it["image_url"] and it["image_url"]:
                cur_it["image_url"] = it["image_url"]
            if it["popularity_badge"] and not cur_it["popularity_badge"]:
                cur_it["popularity_badge"] = it["popularity_badge"]
            if (it["rating_count"] or 0) > (cur_it["rating_count"] or 0):
                cur_it["rating_count"] = it["rating_count"]
                cur_it["thumbs_up_pct"] = it["thumbs_up_pct"]

    prices_rows: list[tuple] = []
    delivery_rows: list[tuple] = []

    for it in ue_dedup.values():
        bid = it["branch_id"]
        bm = branch_meta[bid]
        name_clean = it["name_clean"]
        cat_clean = it["cat_clean"]
        desc_clean = it["desc_clean"]

        llm_cls = text_cls_map.get(it["menu_item_id"])
        if llm_cls and llm_cls.get("dish_type"):
            dtype = normalize_dish_type(llm_cls["dish_type"])
            name_zh = clean_text(llm_cls.get("name_zh")) or split_bilingual_name(name_clean)[0]
            name_en = clean_text(llm_cls.get("name_en")) or split_bilingual_name(name_clean)[1]
        else:
            dtype, _ = classify_dish_rule(name_clean, cat_clean, desc_clean)
            name_zh, name_en = split_bilingual_name(name_clean)

        # Explicit dietary markers in name/description (only explicit tags like (V), (VG), (GF), Halal)
        dietary_tags = []
        combined = f"{name_clean} {desc_clean or ''}"
        if re.search(r"\(\s*v\s*\)|\[\s*v\s*\]|\bvegetarian\b", combined, re.I):
            dietary_tags.append("vegetarian")
        if re.search(r"\(\s*vg\s*\)|\[\s*vg\s*\]|\bvegan\b", combined, re.I):
            dietary_tags.append("vegan")
        if re.search(r"\(\s*gf\s*\)|\[\s*gf\s*\]|\bgluten[- ]?free\b", combined, re.I):
            dietary_tags.append("gluten_free")
        if re.search(r"\bhalal\b", combined, re.I):
            dietary_tags.append("halal")

        dish_id = upsert_dish_entity(
            restaurant_id=bid,
            area_id=bm["area_id"],
            name_original=name_clean,
            name_zh=name_zh,
            name_en=name_en,
            dish_type=dtype,
            original_category=cat_clean,
            description=desc_clean,
            dietary_tags=dietary_tags,
            channel="UBER_EATS",
            cv_annotated=0,
            extraction_method="PLAYWRIGHT_DOM",
            canonical_menu_item_id=it["menu_item_id"],
            image_url=it["image_url"],
        )

        price_str = parse_clean_price(it["base_price"])
        if price_str is None:
            pstatus = "UNPRICED"
        elif price_str == "0.00":
            pstatus = "ZERO_REQUIRES_OPTIONS"
            audit["ue_zero_price_rows"] += 1
        else:
            pstatus = "VALID"

        vkey = it["variant_key"] or "REGULAR"
        vlabel = clean_text(it["variant_label"]) or ("Regular" if vkey == "REGULAR" else vkey)
        deliv_fee = parse_clean_price(it["delivery_fee"])
        price_id = stable_id("price", bid, dish_id, "UBER_EATS", "DELIVERY", vkey, price_str or "NULL")
        row_id = stable_id("delivery_ue", bid, dish_id, vkey, price_str or "NULL")

        prices_rows.append(
            (
                price_id,
                bid,
                dish_id,
                "UBER_EATS",
                "DELIVERY",
                vkey,
                vlabel,
                price_str,
                f"${price_str}" if price_str is not None else None,
                it["currency"] or "AUD",
                it["tax_status"] or "INCLUSIVE",
                "MENU_SUBTOTAL",
                deliv_fee,
                pstatus,
                "PLAYWRIGHT_DOM",
                "OBSERVED",
                "1.000",
                None,
                it["offer_id"],
                it["offer_version_id"],
                it["observed_at"],
                "DRAFT",
                now_iso,
            )
        )

        delivery_rows.append(
            (
                row_id,
                bid,
                dish_id,
                price_id,
                bm["area_id"],
                bm["suburb"],
                bm["name_original"],
                name_clean,
                name_zh,
                name_en,
                dtype,
                DISH_TYPE_MAP[dtype].zh,
                cat_clean,
                desc_clean,
                vkey,
                vlabel,
                price_str,
                it["currency"] or "AUD",
                deliv_fee,
                pstatus,
                it["thumbs_up_pct"],
                it["rating_count"],
                clean_text(it["popularity_badge"]),
                it["image_url"],
                it["external_item_id"],
                bm["ubereats_url"],
                it["observed_at"],
                "DRAFT",
            )
        )

    audit["ue_final_rows"] = len(delivery_rows)

    # 5. Process GOOGLE_MAPS (堂食表): CV/OCR menu items + Google Maps Highlights + Dish Photo CV
    # First deduplicate CV-extracted items per restaurant by (normalized_name_key, variant_key)
    gm_items_by_key: dict[tuple[str, str, str], dict] = {}
    gm_ocr_name_keys_by_branch: dict[str, set[str]] = defaultdict(set)

    # Pass 5a: MENU_IMAGE_OCR items first (highest priority for Google Maps dine-in)
    for bid, dlist in cv_dishes_by_branch.items():
        for raw_d in dlist:
            if raw_d.get("record_origin") != "MENU_IMAGE_OCR":
                continue
            audit["gm_cv_raw_dishes"] += 1
            name_orig = clean_text(raw_d.get("name_original"))
            if not name_orig:
                continue
            src_img_id = raw_d.get("source_menu_image_id")
            if src_img_id not in img_rel_path_by_id:
                src_img_id = None

            nkey = normalize_name_key(name_orig) or name_orig.lower()
            vlabel = clean_text(raw_d.get("variant_label"))
            vkey = normalize_variant_key(vlabel)
            price_str = parse_clean_price(raw_d.get("base_price"))
            pstatus = raw_d.get("price_status") or ("VALID" if price_str else "UNPRICED")
            if pstatus == "VALID" and price_str is None:
                pstatus = "UNPRICED"
            if pstatus != "VALID":
                price_str = None
            elif price_str == "0.00":
                pstatus = "ZERO_REQUIRES_OPTIONS"

            dtype = normalize_dish_type(raw_d.get("dish_type"))
            name_zh = clean_text(raw_d.get("name_zh")) or split_bilingual_name(name_orig)[0]
            name_en = clean_text(raw_d.get("name_en")) or split_bilingual_name(name_orig)[1]
            conf = float(raw_d.get("confidence") or 0.90)
            conf = max(0.0, min(1.0, conf))

            item_rec = {
                "branch_id": bid,
                "name_original": name_orig,
                "name_zh": name_zh,
                "name_en": name_en,
                "nkey": nkey,
                "dish_type": dtype,
                "original_category": clean_text(raw_d.get("original_category")),
                "description": clean_text(raw_d.get("description")),
                "variant_key": vkey,
                "variant_label": vlabel or ("Regular" if vkey == "REGULAR" else vkey),
                "base_price": price_str,
                "price_raw_text": clean_text(raw_d.get("price_raw_text")),
                "price_status": pstatus,
                "dietary_tags": [t for t in (raw_d.get("dietary_tags") or []) if t],
                "record_origin": "MENU_IMAGE_OCR",
                "source_menu_image_id": src_img_id,
                "popularity_badge": None,
                "image_url": None,
                "extraction_method": "CV_VLM_OCR",
                "evidence_type": "INFERRED",
                "confidence": conf,
                "canonical_menu_item_id": None,
                "canonical_offer_id": None,
                "canonical_offer_version_id": None,
                "observed_at": img_obs_by_id.get(src_img_id) if src_img_id else branch_meta[bid]["observed_at"],
            }

            dedup_key = (bid, nkey, vkey)
            if dedup_key not in gm_items_by_key:
                gm_items_by_key[dedup_key] = item_rec
                gm_ocr_name_keys_by_branch[bid].add(nkey)
                if name_en:
                    gm_ocr_name_keys_by_branch[bid].add(normalize_name_key(name_en))
                if name_zh:
                    gm_ocr_name_keys_by_branch[bid].add(normalize_name_key(name_zh))
            else:
                audit["gm_cv_dedup_merged"] += 1
                prev = gm_items_by_key[dedup_key]
                # Prefer VALID priced record, then higher confidence, then richer description
                prev_rank = (1 if prev["price_status"] == "VALID" else 0, prev["confidence"], len(prev["description"] or ""))
                new_rank = (1 if item_rec["price_status"] == "VALID" else 0, item_rec["confidence"], len(item_rec["description"] or ""))
                if new_rank > prev_rank:
                    # Preserve any bilingual names or tags from prev
                    if not item_rec["name_zh"] and prev["name_zh"]:
                        item_rec["name_zh"] = prev["name_zh"]
                    if not item_rec["name_en"] and prev["name_en"]:
                        item_rec["name_en"] = prev["name_en"]
                    if not item_rec["description"] and prev["description"]:
                        item_rec["description"] = prev["description"]
                    gm_items_by_key[dedup_key] = item_rec
                else:
                    if not prev["name_zh"] and item_rec["name_zh"]:
                        prev["name_zh"] = item_rec["name_zh"]
                    if not prev["name_en"] and item_rec["name_en"]:
                        prev["name_en"] = item_rec["name_en"]
                    if not prev["description"] and item_rec["description"]:
                        prev["description"] = item_rec["description"]

    # Pass 5b: Google Maps Menu Highlights (722 items)
    gm_highlights = scur.execute(
        """
        SELECT o.offer_id, o.branch_id, o.variant_key, o.variant_label,
               mi.menu_item_id, mi.name_original,
               mir.category_name, mir.description, mir.image_url,
               ov.offer_version_id, ov.observed_at,
               ir.popularity_badge
        FROM offer o
        JOIN menu_item mi ON mi.menu_item_id = o.menu_item_id
        JOIN menu_item_revision mir ON mir.menu_item_revision_id = mi.current_revision_id
        JOIN offer_version ov ON ov.offer_version_id = o.current_offer_version_id
        LEFT JOIN menu_item_rating ir
          ON ir.menu_item_id = mi.menu_item_id AND ir.channel = 'GOOGLE_MAPS' AND ir.is_current = 1
        WHERE o.channel = 'GOOGLE_MAPS'
        ORDER BY o.branch_id, mi.name_original
        """
    ).fetchall()
    audit["gm_highlights_raw"] = len(gm_highlights)

    for hl in gm_highlights:
        bid = hl["branch_id"]
        name_orig = html.unescape(hl["name_original"] or "").strip()
        if not name_orig:
            continue
        nkey = normalize_name_key(name_orig) or name_orig.lower()

        # Check if already present in OCR items for this branch
        matched_keys = [k for k in gm_items_by_key if k[0] == bid and (k[1] == nkey or normalize_name_key(gm_items_by_key[k]["name_en"] or "") == nkey)]
        if matched_keys:
            audit["gm_highlights_enriched_ocr"] += 1
            for mk in matched_keys:
                rec = gm_items_by_key[mk]
                if not rec["image_url"] and hl["image_url"]:
                    rec["image_url"] = hl["image_url"]
                if not rec["popularity_badge"]:
                    rec["popularity_badge"] = clean_text(hl["popularity_badge"]) or "Popular on Google Maps"
                if not rec["canonical_menu_item_id"]:
                    rec["canonical_menu_item_id"] = hl["menu_item_id"]
                    rec["canonical_offer_id"] = hl["offer_id"]
                    rec["canonical_offer_version_id"] = hl["offer_version_id"]
            continue

        llm_cls = text_cls_map.get(hl["menu_item_id"])
        if llm_cls and llm_cls.get("dish_type"):
            dtype = normalize_dish_type(llm_cls["dish_type"])
            name_zh = clean_text(llm_cls.get("name_zh")) or split_bilingual_name(name_orig)[0]
            name_en = clean_text(llm_cls.get("name_en")) or split_bilingual_name(name_orig)[1]
        else:
            dtype, _ = classify_dish_rule(name_orig, hl["category_name"], hl["description"])
            name_zh, name_en = split_bilingual_name(name_orig)

        dedup_key = (bid, nkey, "REGULAR")
        if dedup_key not in gm_items_by_key:
            audit["gm_highlights_added_standalone"] += 1
            gm_items_by_key[dedup_key] = {
                "branch_id": bid,
                "name_original": name_orig,
                "name_zh": name_zh,
                "name_en": name_en,
                "nkey": nkey,
                "dish_type": dtype,
                "original_category": "Highlights",
                "description": clean_text(hl["description"]),
                "variant_key": "REGULAR",
                "variant_label": "Regular",
                "base_price": None,
                "price_raw_text": None,
                "price_status": "UNPRICED",
                "dietary_tags": [],
                "record_origin": "GMAPS_HIGHLIGHT",
                "source_menu_image_id": None,
                "popularity_badge": clean_text(hl["popularity_badge"]) or "Popular on Google Maps",
                "image_url": hl["image_url"],
                "extraction_method": "PLAYWRIGHT_DOM",
                "evidence_type": "OBSERVED",
                "confidence": 1.0,
                "canonical_menu_item_id": hl["menu_item_id"],
                "canonical_offer_id": hl["offer_id"],
                "canonical_offer_version_id": hl["offer_version_id"],
                "observed_at": hl["observed_at"],
            }

    # Pass 5c: DISH_PHOTO_CV items (visually recognized dishes from real dish/drink photos)
    for bid, dlist in cv_dishes_by_branch.items():
        for raw_d in dlist:
            if raw_d.get("record_origin") != "DISH_PHOTO_CV":
                continue
            name_orig = clean_text(raw_d.get("name_original"))
            if not name_orig:
                continue
            src_img_id = raw_d.get("source_menu_image_id")
            if src_img_id not in img_rel_path_by_id:
                src_img_id = None
            nkey = normalize_name_key(name_orig) or name_orig.lower()
            name_zh = clean_text(raw_d.get("name_zh")) or split_bilingual_name(name_orig)[0]
            name_en = clean_text(raw_d.get("name_en")) or split_bilingual_name(name_orig)[1]

            # Skip if already represented via MENU_IMAGE_OCR or GMAPS_HIGHLIGHT or earlier DISH_PHOTO_CV
            alt_keys = {nkey}
            if name_zh:
                alt_keys.add(normalize_name_key(name_zh))
            if name_en:
                alt_keys.add(normalize_name_key(name_en))
            already = any((bid, ak, "REGULAR") in gm_items_by_key or ak in gm_ocr_name_keys_by_branch[bid] for ak in alt_keys if ak)
            if already:
                continue

            dtype = normalize_dish_type(raw_d.get("dish_type"))
            conf = max(0.0, min(1.0, float(raw_d.get("confidence") or 0.80)))
            dedup_key = (bid, nkey, "REGULAR")
            gm_items_by_key[dedup_key] = {
                "branch_id": bid,
                "name_original": name_orig,
                "name_zh": name_zh,
                "name_en": name_en,
                "nkey": nkey,
                "dish_type": dtype,
                "original_category": "Dish Photo (CV)",
                "description": clean_text(raw_d.get("description")),
                "variant_key": "REGULAR",
                "variant_label": "Regular",
                "base_price": None,
                "price_raw_text": None,
                "price_status": "UNPRICED",
                "dietary_tags": [t for t in (raw_d.get("dietary_tags") or []) if t],
                "record_origin": "DISH_PHOTO_CV",
                "source_menu_image_id": src_img_id,
                "popularity_badge": None,
                "image_url": None,
                "extraction_method": "CV_DISH_VISION",
                "evidence_type": "INFERRED",
                "confidence": conf,
                "canonical_menu_item_id": None,
                "canonical_offer_id": None,
                "canonical_offer_version_id": None,
                "observed_at": img_obs_by_id.get(src_img_id) if src_img_id else branch_meta[bid]["observed_at"],
            }
            audit["gm_dish_photo_cv_added"] += 1

    # Write all Google Maps dine-in items into dishes_registry, prices_rows, and dine_in_rows
    dine_in_rows: list[tuple] = []
    for rec in gm_items_by_key.values():
        bid = rec["branch_id"]
        bm = branch_meta[bid]
        dtype = rec["dish_type"]
        dish_id = upsert_dish_entity(
            restaurant_id=bid,
            area_id=bm["area_id"],
            name_original=rec["name_original"],
            name_zh=rec["name_zh"],
            name_en=rec["name_en"],
            dish_type=dtype,
            original_category=rec["original_category"],
            description=rec["description"],
            dietary_tags=rec["dietary_tags"],
            channel="GOOGLE_MAPS",
            cv_annotated=1 if rec["record_origin"] in ("MENU_IMAGE_OCR", "DISH_PHOTO_CV") else 0,
            extraction_method=rec["extraction_method"],
            canonical_menu_item_id=rec["canonical_menu_item_id"],
            source_menu_image_id=rec["source_menu_image_id"],
            image_url=rec["image_url"],
        )

        price_str = rec["base_price"]
        pstatus = rec["price_status"]
        if pstatus == "VALID":
            audit["gm_priced_rows"] += 1
        vkey = rec["variant_key"]
        src_img_id = rec["source_menu_image_id"]

        price_id = stable_id("price", bid, dish_id, "GOOGLE_MAPS", "DINE_IN", vkey, rec["record_origin"], price_str or "NULL")
        row_id = stable_id("dinein_gm", bid, dish_id, vkey, rec["record_origin"], price_str or "NULL")
        conf_str = f"{rec['confidence']:.3f}"

        prices_rows.append(
            (
                price_id,
                bid,
                dish_id,
                "GOOGLE_MAPS",
                "DINE_IN",
                vkey,
                rec["variant_label"],
                price_str,
                rec["price_raw_text"],
                "AUD",
                "INCLUSIVE" if pstatus == "VALID" else "UNKNOWN",
                "MENU_SUBTOTAL",
                None,
                pstatus,
                rec["extraction_method"],
                rec["evidence_type"],
                conf_str,
                src_img_id,
                rec["canonical_offer_id"],
                rec["canonical_offer_version_id"],
                rec["observed_at"],
                "DRAFT",
                now_iso,
            )
        )

        dine_in_rows.append(
            (
                row_id,
                bid,
                dish_id,
                price_id,
                bm["area_id"],
                bm["suburb"],
                bm["name_original"],
                rec["name_original"],
                rec["name_zh"],
                rec["name_en"],
                dtype,
                DISH_TYPE_MAP[dtype].zh,
                rec["original_category"],
                rec["description"],
                vkey,
                rec["variant_label"],
                price_str,
                rec["price_raw_text"],
                "AUD",
                pstatus,
                rec["record_origin"],
                src_img_id,
                img_rel_path_by_id.get(src_img_id) if src_img_id else None,
                rec["popularity_badge"],
                rec["image_url"],
                rec["extraction_method"],
                rec["evidence_type"],
                conf_str,
                rec["observed_at"],
                "DRAFT",
            )
        )

    audit["gm_final_rows"] = len(dine_in_rows)

    # 6. Insert dishes, prices, delivery_ubereats, dine_in_google_maps
    for entry in dishes_registry.values():
        chans = entry["channels"]
        if len(chans) == 2:
            src_ch = "BOTH"
        else:
            src_ch = next(iter(chans))
        dcur.execute(
            """
            INSERT INTO dishes (
                dish_id, restaurant_id, area_id, name_original, name_zh, name_en,
                normalized_name_key, dish_type, dish_type_zh, original_category,
                description, dietary_tags_json, source_channels, cv_annotated,
                extraction_method, canonical_menu_item_id, source_menu_image_id,
                image_url, workflow_state, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry["dish_id"],
                entry["restaurant_id"],
                entry["area_id"],
                entry["name_original"],
                entry["name_zh"],
                entry["name_en"],
                entry["normalized_name_key"],
                entry["dish_type"],
                entry["dish_type_zh"],
                entry["original_category"],
                entry["description"],
                json.dumps(entry["dietary_tags"], ensure_ascii=False) if entry["dietary_tags"] else None,
                src_ch,
                entry["cv_annotated"],
                entry["extraction_method"],
                entry["canonical_menu_item_id"],
                entry["source_menu_image_id"],
                entry["image_url"],
                "DRAFT",
                now_iso,
                now_iso,
            ),
        )

    # Deduplicate prices_rows by primary key (defensive in case two variants normalized identically)
    seen_price_ids: set[str] = set()
    unique_prices_rows = []
    for pr in prices_rows:
        if pr[0] not in seen_price_ids:
            seen_price_ids.add(pr[0])
            unique_prices_rows.append(pr)

    dcur.executemany(
        """
        INSERT INTO prices (
            price_id, restaurant_id, dish_id, source_channel, fulfillment_type,
            variant_key, variant_label, base_price, price_raw_text, currency,
            tax_status, budget_scope, delivery_fee, price_status,
            extraction_method, evidence_type, confidence, source_menu_image_id,
            canonical_offer_id, canonical_offer_version_id, observed_at,
            workflow_state, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        unique_prices_rows,
    )

    seen_ue_ids: set[str] = set()
    unique_delivery_rows = [r for r in delivery_rows if not (r[0] in seen_ue_ids or seen_ue_ids.add(r[0]))]
    dcur.executemany(
        """
        INSERT INTO delivery_ubereats (
            id, restaurant_id, dish_id, price_id, area_id, suburb, restaurant_name,
            dish_name_original, dish_name_zh, dish_name_en, dish_type, dish_type_zh,
            original_category, description, variant_key, variant_label, base_price,
            currency, delivery_fee, price_status, thumbs_up_pct, rating_count,
            popularity_badge, image_url, external_item_id, ubereats_store_url,
            observed_at, workflow_state
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        unique_delivery_rows,
    )

    seen_gm_ids: set[str] = set()
    unique_dinein_rows = [r for r in dine_in_rows if not (r[0] in seen_gm_ids or seen_gm_ids.add(r[0]))]
    dcur.executemany(
        """
        INSERT INTO dine_in_google_maps (
            id, restaurant_id, dish_id, price_id, area_id, suburb, restaurant_name,
            dish_name_original, dish_name_zh, dish_name_en, dish_type, dish_type_zh,
            original_category, description, variant_key, variant_label, base_price,
            price_raw_text, currency, price_status, record_origin, source_menu_image_id,
            source_image_rel_path, popularity_badge, image_url, extraction_method,
            evidence_type, confidence, observed_at, workflow_state
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        unique_dinein_rows,
    )

    # 7. Backfill aggregate counts & flags on restaurants
    dcur.execute(
        """
        UPDATE restaurants
        SET ubereats_dish_count = (SELECT COUNT(*) FROM delivery_ubereats u WHERE u.restaurant_id = restaurants.restaurant_id),
            gmaps_dish_count = (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.restaurant_id = restaurants.restaurant_id),
            gmaps_priced_dish_count = (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.restaurant_id = restaurants.restaurant_id AND g.price_status = 'VALID'),
            menu_image_count = (SELECT COUNT(*) FROM menu_image_cv_annotations m WHERE m.restaurant_id = restaurants.restaurant_id),
            menu_price_image_count = (SELECT COUNT(*) FROM menu_image_cv_annotations m WHERE m.restaurant_id = restaurants.restaurant_id AND m.image_category = 'MENU_PRICE_LIST'),
            has_ubereats_menu = CASE WHEN (SELECT COUNT(*) FROM delivery_ubereats u WHERE u.restaurant_id = restaurants.restaurant_id) > 0 THEN 1 ELSE 0 END,
            has_gmaps_menu_images = CASE WHEN (SELECT COUNT(*) FROM menu_image_cv_annotations m WHERE m.restaurant_id = restaurants.restaurant_id) > 0 THEN 1 ELSE 0 END,
            has_gmaps_priced_menu = CASE WHEN (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.restaurant_id = restaurants.restaurant_id AND g.price_status = 'VALID') > 0 THEN 1 ELSE 0 END,
            has_gmaps_highlights = CASE WHEN (SELECT COUNT(*) FROM dine_in_google_maps g WHERE g.restaurant_id = restaurants.restaurant_id AND g.record_origin = 'GMAPS_HIGHLIGHT') > 0 THEN 1 ELSE 0 END
        """
    )

    # Verify foreign key integrity!
    fk_errors = dcur.execute("PRAGMA foreign_key_check").fetchall()
    if fk_errors:
        raise RuntimeError(f"Foreign key violations detected: {fk_errors[:10]}")

    dst.commit()

    ordered_tables = [
        "dish_type_taxonomy",
        "restaurants",
        "menu_image_cv_annotations",
        "dishes",
        "prices",
        "delivery_ubereats",
        "dine_in_google_maps",
    ]
    export_mysql_dump(dst, OUT_MYSQL, MYSQL_DDL, ordered_tables)
    export_csvs(dst, OUT_CSV_DIR, ordered_tables)

    # 8. Also build enriched canonical V1+V2+V3 SQLite copy (preserving original large_lunch_local.sqlite untouched!)
    shutil.copy2(CANONICAL_SQLITE_IN, OUT_CANONICAL_SQLITE)
    can = sqlite3.connect(OUT_CANONICAL_SQLITE)
    can.executescript(SQLITE_DDL)
    # Attach annotated DB and copy V3 tables in + enrich branch.cuisine_tags_json & menu_image.image_category
    can.execute("ATTACH DATABASE ? AS ann", (str(OUT_SQLITE),))
    for tbl in ordered_tables:
        can.execute(f'DELETE FROM "{tbl}"')
        can.execute(f'INSERT INTO "{tbl}" SELECT * FROM ann."{tbl}"')
    # Enrich canonical branch.cuisine_tags_json where missing
    can.execute(
        """
        UPDATE branch
        SET cuisine_tags_json = (SELECT r.cuisine_tags_json FROM ann.restaurants r WHERE r.restaurant_id = branch.branch_id)
        WHERE (cuisine_tags_json IS NULL OR cuisine_tags_json = '[]')
          AND EXISTS (SELECT 1 FROM ann.restaurants r WHERE r.restaurant_id = branch.branch_id AND r.cuisine_tags_json IS NOT NULL)
        """
    )
    # Enrich canonical menu_image.image_category from CV annotations (map into V2 enum MENU/DISH/STOREFRONT)
    can.execute(
        """
        UPDATE menu_image
        SET image_category = (
            SELECT CASE m.image_category
                WHEN 'MENU_PRICE_LIST' THEN 'MENU'
                WHEN 'MENU_NO_PRICE' THEN 'MENU'
                WHEN 'DISH_PHOTO' THEN 'DISH'
                WHEN 'DRINK_PHOTO' THEN 'DISH'
                WHEN 'STOREFRONT' THEN 'STOREFRONT'
                ELSE 'OTHER'
            END
            FROM ann.menu_image_cv_annotations m
            WHERE m.menu_image_id = menu_image.menu_image_id
        )
        WHERE EXISTS (SELECT 1 FROM ann.menu_image_cv_annotations m WHERE m.menu_image_id = menu_image.menu_image_id)
        """
    )
    can.commit()
    can.execute("DETACH DATABASE ann")
    can.close()

    # Collect comprehensive stats for audit report
    stats = {
        "audit": audit,
        "table_counts": {tbl: dcur.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0] for tbl in ordered_tables},
        "area_summary": [dict(r) for r in dst.execute("SELECT * FROM v_area_summary").fetchall()] if False else [],
    }
    dst.row_factory = sqlite3.Row
    stats["area_summary"] = [dict(r) for r in dst.execute("SELECT * FROM v_area_summary").fetchall()]
    stats["dish_type_distribution"] = [dict(r) for r in dst.execute("SELECT * FROM v_dish_type_distribution").fetchall()]
    stats["image_category_distribution"] = [
        dict(r)
        for r in dst.execute(
            "SELECT image_category, COUNT(*) cnt, SUM(extracted_dish_count) extracted_dishes FROM menu_image_cv_annotations GROUP BY image_category ORDER BY cnt DESC"
        ).fetchall()
    ]
    stats["dine_in_origin_breakdown"] = [
        dict(r)
        for r in dst.execute(
            "SELECT record_origin, price_status, COUNT(*) cnt FROM dine_in_google_maps GROUP BY record_origin, price_status ORDER BY record_origin, price_status"
        ).fetchall()
    ]
    stats["cross_channel_dishes"] = dst.execute("SELECT COUNT(*) FROM dishes WHERE source_channels='BOTH'").fetchone()[0]
    stats["price_comparisons_count"] = dst.execute("SELECT COUNT(*) FROM v_price_comparison_dinein_vs_delivery").fetchone()[0]
    stats["restaurants_with_any_dish"] = dst.execute(
        "SELECT COUNT(*) FROM restaurants WHERE ubereats_dish_count > 0 OR gmaps_dish_count > 0"
    ).fetchone()[0]
    stats["restaurants_with_any_priced_dish"] = dst.execute(
        "SELECT COUNT(*) FROM restaurants WHERE has_ubereats_menu = 1 OR has_gmaps_priced_menu = 1"
    ).fetchone()[0]
    stats["restaurants_missing_cuisine"] = dst.execute(
        "SELECT COUNT(*) FROM restaurants WHERE cuisine_tags_json IS NULL OR cuisine_tags_json = '[]'"
    ).fetchone()[0]

    OUT_AUDIT_JSON.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    dst.close()
    src.close()


if __name__ == "__main__":
    main()

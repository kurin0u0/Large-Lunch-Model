"""Prepare balanced, bounded-size multimodal CV annotation jobs for all 722 menu images across 86 restaurants."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from collections import defaultdict

REPO_ROOT = Path(__file__).resolve().parents[2]
SQLITE_PATH = REPO_ROOT / "data" / "exports" / "large_lunch_local.sqlite"
OCR_PATH = REPO_ROOT / "data" / "annotated" / "prescan" / "ocr_results.json"
OUT_PATH = REPO_ROOT / "data" / "annotated" / "prescan" / "cv_jobs.json"


def main() -> None:
    ocr_rows = json.loads(OCR_PATH.read_text(encoding="utf-8"))
    ocr_by_id = {r["menu_image_id"]: r for r in ocr_rows}

    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row

    branches = {
        r["branch_id"]: dict(r)
        for r in conn.execute(
            """
            SELECT branch_id, area_id, suburb, name_original, venue_type, cuisine_tags_json, address_full
            FROM branch
            ORDER BY area_id, name_original
            """
        )
    }

    images_by_branch: dict[str, list[dict]] = defaultdict(list)
    for r in conn.execute(
        """
        SELECT menu_image_id, branch_id, local_rel_path, width_px, height_px, sort_order, caption
        FROM menu_image
        ORDER BY branch_id, sort_order
        """
    ):
        d = dict(r)
        o = ocr_by_id.get(d["menu_image_id"], {})
        d["abs_path"] = str(REPO_ROOT / "data" / "raw" / d["local_rel_path"])
        d["ocr_line_count"] = o.get("line_count", 0)
        d["ocr_char_count"] = o.get("char_count", 0)
        d["ocr_price_tokens"] = o.get("price_token_count", 0)
        # Keep truncated OCR lines (max 220 lines) as cross-check hint for VLM
        lines = o.get("lines", [])
        d["ocr_preview_lines"] = lines[:220]
        images_by_branch[d["branch_id"]].append(d)

    jobs: list[dict] = []
    for branch_id, b in branches.items():
        imgs = images_by_branch.get(branch_id, [])
        if not imgs:
            continue

        # Partition into dense menus, medium menus, and low-text dish/venue photos
        dense = [im for im in imgs if im["ocr_line_count"] >= 110 or im["ocr_price_tokens"] >= 35]
        medium = [
            im for im in imgs
            if im not in dense and (im["ocr_line_count"] >= 20 or im["ocr_price_tokens"] >= 2)
        ]
        photos = [im for im in imgs if im not in dense and im not in medium]

        chunks: list[tuple[str, list[dict]]] = []

        # Dense menu pages: 1 image per job so VLM extracts every single dish with zero truncation
        for im in dense:
            chunks.append(("dense_menu", [im]))

        # Medium menu pages: pack up to 3 images and <= 200 OCR lines per job
        cur_batch: list[dict] = []
        cur_lines = 0
        for im in medium:
            if cur_batch and (len(cur_batch) >= 3 or cur_lines + im["ocr_line_count"] > 200):
                chunks.append(("medium_menu", cur_batch))
                cur_batch = []
                cur_lines = 0
            cur_batch.append(im)
            cur_lines += im["ocr_line_count"]
        if cur_batch:
            chunks.append(("medium_menu", cur_batch))

        # Low-text dish/storefront photos: pack up to 6 images per job
        for i in range(0, len(photos), 6):
            chunks.append(("photo_batch", photos[i : i + 6]))

        for idx, (kind, chunk_imgs) in enumerate(chunks, start=1):
            job_id = f"{branch_id[:8]}_p{idx:02d}_{kind}"
            jobs.append(
                {
                    "job_id": job_id,
                    "chunk_kind": kind,
                    "chunk_index": idx,
                    "chunk_total": len(chunks),
                    "branch_id": branch_id,
                    "area_id": b["area_id"],
                    "restaurant_name": b["name_original"],
                    "venue_type": b["venue_type"],
                    "existing_cuisine_tags": json.loads(b["cuisine_tags_json"]) if b["cuisine_tags_json"] else [],
                    "images": chunk_imgs,
                }
            )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")

    by_kind = defaultdict(int)
    imgs_by_kind = defaultdict(int)
    for j in jobs:
        by_kind[j["chunk_kind"]] += 1
        imgs_by_kind[j["chunk_kind"]] += len(j["images"])
    print(f"Generated {len(jobs)} CV jobs covering {sum(len(j['images']) for j in jobs)} images across {len(images_by_branch)} branches:")
    for k in sorted(by_kind):
        print(f"  {k}: {by_kind[k]} jobs ({imgs_by_kind[k]} images)")


if __name__ == "__main__":
    main()

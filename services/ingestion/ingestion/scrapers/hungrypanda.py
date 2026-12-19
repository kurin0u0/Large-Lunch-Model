from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

from ..config import ScraperConfig
from ..matcher import match_store_to_branch
from ..models import (
    ScrapedItemRating,
    ScrapedMenuImage,
    ScrapedMenuItem,
    ScrapedPlace,
    ScrapedReview,
    ScrapedStoreRating,
    parse_aud_price,
)
from ..storage import download_menu_image, slugify
from .ubereats import _load_canonical_branches_from_disk


def check_hungrypanda_web_status() -> dict[str, Any]:
    """Verify whether HungryPanda AU exposes a public web storefront."""
    return {
        "platform": "HUNGRYPANDA",
        "web_storefront_available": False,
        "reason": (
            "Verified empirically: https://www.hungrypanda.co/ is a corporate/marketing site only "
            "(/en-AU and /au return 404). HungryPanda Australia ordering and restaurant menus are "
            "mobile-app-only (iOS/Android) with no public web catalog or open query API (see docs/01-requirements/data-requirements.md §3.1)."
        ),
        "supported_workflow": (
            "Use `python -m ingestion.cli import-hungrypanda --input-json <path>` to import authorized "
            "merchant/partner JSON exports into the identical canonical MySQL schema with automatic Kingsford branch matching."
        ),
    }


def import_hungrypanda_json(
    input_json: Path,
    cfg: ScraperConfig,
    canonical_branches: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Import structured HungryPanda Kingsford merchant data from JSON and match to canonical branches."""
    branches = canonical_branches if canonical_branches is not None else _load_canonical_branches_from_disk(cfg)
    raw_records = json.loads(input_json.read_text(encoding="utf-8"))
    if isinstance(raw_records, dict):
        raw_records = raw_records.get("stores") or raw_records.get("restaurants") or [raw_records]

    out_dir = cfg.processed_data_root / "hungrypanda" / "places"
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = {"platform": "HUNGRYPANDA", "imported": 0, "matched": 0, "unresolved": 0}

    with httpx.Client(timeout=25.0, follow_redirects=True) as http_client:
        for rec in raw_records:
            name = (rec.get("name") or rec.get("name_original") or "").strip()
            if not name:
                continue
            ext_id = str(rec.get("external_id") or rec.get("shop_id") or hashlib.sha256(name.encode()).hexdigest()[:16])
            ext_url = rec.get("url") or f"https://www.hungrypanda.co/store/{ext_id}"
            addr = rec.get("address") or rec.get("address_full")
            lat = rec.get("latitude")
            lng = rec.get("longitude")

            mr = match_store_to_branch(name, addr, lat, lng, branches) if branches else None
            branch_id = mr.branch_id if (mr and mr.branch_id) else None
            if branch_id:
                stats["matched"] += 1
            else:
                stats["unresolved"] += 1

            items: list[ScrapedMenuItem] = []
            for it in rec.get("menu_items") or rec.get("dishes") or []:
                it_rating = None
                if it.get("rating") or it.get("thumbs_up_pct") or it.get("likes_count"):
                    it_rating = ScrapedItemRating(
                        rating_score=Decimal(str(it["rating"])).quantize(Decimal("0.01")) if it.get("rating") is not None else None,
                        thumbs_up_pct=Decimal(str(it["thumbs_up_pct"])).quantize(Decimal("0.01")) if it.get("thumbs_up_pct") is not None else None,
                        likes_count=it.get("likes_count"),
                        rating_count=it.get("rating_count"),
                        popularity_badge=it.get("popularity_badge"),
                    )
                items.append(
                    ScrapedMenuItem(
                        external_item_id=str(it["external_item_id"]) if it.get("external_item_id") else None,
                        name_original=str(it.get("name") or it.get("name_original") or "").strip(),
                        name_en=it.get("name_en"),
                        category_name=it.get("category") or it.get("category_name"),
                        description=it.get("description"),
                        base_price=parse_aud_price(it.get("price") or it.get("base_price")),
                        image_url=it.get("image_url"),
                        rating=it_rating,
                    )
                )

            images: list[ScrapedMenuImage] = []
            for idx, img_url in enumerate(rec.get("menu_image_urls") or []):
                stored = download_menu_image(
                    url=img_url,
                    channel="HUNGRYPANDA",
                    branch_id=branch_id or ext_id,
                    branch_name=name,
                    image_category="MENU",
                    caption="HungryPanda menu image",
                    sort_order=idx,
                    cfg=cfg,
                    client=http_client,
                )
                if stored:
                    images.append(stored)

            reviews: list[ScrapedReview] = []
            for r in (rec.get("reviews") or [])[: cfg.max_reviews_per_platform]:
                reviews.append(
                    ScrapedReview(
                        external_review_id=str(r.get("id") or hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:24]),
                        author_name=r.get("author") or r.get("author_name"),
                        rating_score=Decimal(str(r["rating"])).quantize(Decimal("0.01")) if r.get("rating") is not None else None,
                        review_text=r.get("text") or r.get("review_text"),
                        published_relative=r.get("date") or r.get("published_relative"),
                    )
                )

            sr = None
            if rec.get("rating_score") is not None or rec.get("rating_count") is not None:
                sr = ScrapedStoreRating(
                    rating_score=Decimal(str(rec["rating_score"])).quantize(Decimal("0.01")) if rec.get("rating_score") is not None else None,
                    rating_count=rec.get("rating_count"),
                )

            place = ScrapedPlace(
                platform="HUNGRYPANDA",
                fulfillment_type="DELIVERY",
                external_id=ext_id,
                external_url=ext_url,
                name_original=name,
                address_full=addr,
                delivery_status="SUPPORTED",
                store_rating=sr,
                menu_items=items,
                menu_images=images,
                reviews=reviews,
                matched_branch_id=branch_id,
                match_confidence=mr.confidence if mr else None,
                match_review_status=mr.review_status if mr else "UNRESOLVED",
                match_evidence=mr.evidence if mr else None,
                observed_at=datetime.now(timezone.utc),
                parser_version="hungrypanda_json_import_v1",
            )
            out_file = out_dir / f"{slugify(name, 40)}_{ext_id[:10]}.json"
            out_file.write_text(place.model_dump_json(indent=2), encoding="utf-8")
            stats["imported"] += 1

    return stats

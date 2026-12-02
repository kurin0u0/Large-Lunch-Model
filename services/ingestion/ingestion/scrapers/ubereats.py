from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote_plus

import httpx
from playwright.async_api import Page, async_playwright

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
from .common import AntiBotBlockedError, check_for_antibot_block, open_browser_context, parse_int_from_text, polite_delay


def _load_canonical_branches_from_disk(cfg: ScraperConfig) -> list[dict[str, Any]]:
    places_dir = cfg.processed_data_root / cfg.gmaps_folder / "places"
    branches: list[dict[str, Any]] = []
    if not places_dir.exists():
        return branches
    for fp in sorted(places_dir.glob("*.json")):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            branches.append(
                {
                    "branch_id": data.get("matched_branch_id")
                    or hashlib.sha256(f"GOOGLE_MAPS:{data['external_id']}".encode()).hexdigest()[:16],
                    "external_id": data["external_id"],
                    "name_original": data["name_original"],
                    "aliases": data.get("aliases") or [],
                    "address_full": data.get("address_full"),
                    "latitude": data.get("latitude"),
                    "longitude": data.get("longitude"),
                    "delivery_links": data.get("delivery_links") or {},
                }
            )
        except Exception:
            continue
    return branches


def _parse_ubereats_item_rating(text: str | None) -> ScrapedItemRating | None:
    if not text:
        return None
    t = text.strip()
    thumbs_pct = None
    rating_count = None
    badge = None
    m_pct = re.search(r"(\d{1,3})%\s*(?:\((\d[\d,]*)\))?", t)
    if m_pct:
        thumbs_pct = Decimal(m_pct.group(1)).quantize(Decimal("0.01"))
        if m_pct.group(2):
            rating_count = int(m_pct.group(2).replace(",", ""))
    m_badge = re.search(r"(#\d+\s+most\s+liked|most\s+liked|popular|best\s+seller)", t, re.I)
    if m_badge:
        badge = m_badge.group(1)
    if thumbs_pct is None and badge is None:
        return None
    return ScrapedItemRating(
        thumbs_up_pct=thumbs_pct,
        rating_count=rating_count,
        popularity_badge=badge,
        raw_rating_text=t[:128],
    )


async def _ensure_ubereats_kingsford_location(page: Page, cfg: ScraperConfig | None = None) -> bool:
    """Set delivery address on Uber Eats AU to cfg.delivery_seed_address so search & store fees work."""
    cfg = cfg or ScraperConfig()
    resp = await page.goto("https://www.ubereats.com/au", wait_until="domcontentloaded", timeout=35000)
    await page.wait_for_timeout(3000)
    await check_for_antibot_block(page, "UBER_EATS", resp.status if resp else None)

    # Check if already on feed with search box or store links
    if "/feed" in page.url or await page.locator('a[href*="/au/store/"]').count() > 2:
        return True

    # Try filling the landing page delivery address box
    addr_inp = page.locator(
        'input[placeholder*="delivery address" i], input[aria-label*="delivery address" i], input#location-typeahead-home-input'
    )
    if await addr_inp.count() > 0:
        try:
            await addr_inp.first.click()
            await addr_inp.first.fill(cfg.delivery_seed_address)
            await page.wait_for_timeout(2000)
            # Pick first autocomplete option
            opt = page.locator('ul[role="listbox"] li, li[id*="location-typeahead-home-item"]').first
            if await opt.count() > 0:
                await opt.click()
                await page.wait_for_timeout(1500)
            find_btn = page.locator('button:has-text("Find Food"), button:has-text("Search here"), button[type="submit"]')
            if await find_btn.count() > 0:
                await find_btn.first.click()
                await page.wait_for_timeout(4000)
            else:
                await addr_inp.first.press("Enter")
                await page.wait_for_timeout(4000)
            await check_for_antibot_block(page, "UBER_EATS")
            return "/feed" in page.url or await page.locator('a[href*="/au/store/"]').count() > 0
        except AntiBotBlockedError:
            raise
        except Exception:
            return False
    return False


async def scrape_ubereats_store_page(
    page: Page,
    store_url: str,
    branch: dict[str, Any],
    cfg: ScraperConfig,
    http_client: httpx.Client,
) -> ScrapedPlace:
    resp = await page.goto(store_url, wait_until="domcontentloaded", timeout=35000)
    await page.wait_for_timeout(3500)
    await check_for_antibot_block(page, "UBER_EATS", resp.status if resp else None)

    # Scroll through page to render full lazy menu sections
    for _ in range(10):
        await page.evaluate("window.scrollBy(0, 1200)")
        await page.wait_for_timeout(400)
    await page.evaluate("window.scrollTo(0, 0)")
    await page.wait_for_timeout(500)

    extracted = await page.evaluate(
        """() => {
            const ldBlocks = [];
            document.querySelectorAll('script[type="application/ld+json"]').forEach(s => {
                try { ldBlocks.push(JSON.parse(s.textContent)); } catch (e) {}
            });
            const h1 = document.querySelector('h1')?.innerText?.trim() || null;
            const bodyText = (document.body.innerText || '').slice(0, 5000);

            const items = [];
            const seen = new Set();
            document.querySelectorAll('li[data-testid*="store-item"], div[data-testid*="store-item"], li').forEach(card => {
                // Skip outer section container <li> elements that wrap a nested <ul> or child <li>
                if (card.tagName === 'LI' && card.querySelector('ul, li')) return;
                const txt = (card.innerText || '').trim();
                if (!txt || txt.length > 700 || !/\\$\\d/.test(txt)) return;
                const lines = txt.split('\\n').map(s => s.trim()).filter(Boolean);
                if (lines.length < 2) return;
                const priceIdx = lines.findIndex(l => /^A?\\$\\d+(?:\\.\\d{1,2})?$/.test(l) || /\\$\\d+\\.\\d{2}/.test(l));
                if (priceIdx <= 0) return;
                // Skip badges like "#1 most liked" if they appear on line 0 before item name
                let nameIdx = 0;
                let topBadge = null;
                if (/^#\\d+\\s+most\\s+liked|popular|featured/i.test(lines[0]) && priceIdx > 1) {
                    topBadge = lines[0];
                    nameIdx = 1;
                }
                const name = lines[nameIdx];
                if (!name || name.length > 140 || seen.has(name.toLowerCase())) return;
                seen.add(name.toLowerCase());
                const priceText = lines[priceIdx];
                const extraLines = lines.filter((_, i) => i !== nameIdx && i !== priceIdx);
                const ratingLine = [topBadge, ...extraLines].filter(Boolean).find(l => /\\d+%|most liked|popular/i.test(l)) || null;
                const descLine = extraLines.find(l => l !== ratingLine && l !== topBadge && l.length > 10 && !/^•$/.test(l)) || null;
                const img = card.querySelector('img')?.src || null;
                let cat = null;
                const ul = card.closest('ul');
                if (ul) {
                    const prev = ul.previousElementSibling;
                    if (prev && prev.innerText && prev.innerText.length < 90) {
                        cat = prev.innerText.trim().split('\\n')[0];
                    }
                }
                items.push({name, priceText, descLine, ratingLine, img, cat});
            });

            const imgs = [...document.querySelectorAll('main img[src^="http"]')].map(i => ({
                src: i.src, alt: i.alt || '', w: i.naturalWidth, h: i.naturalHeight
            })).filter(i => i.w >= 250 || i.h >= 200);

            return {ldBlocks, h1, bodyText, items, imgs: imgs.slice(0, 12)};
        }"""
    )

    store_name = extracted.get("h1") or branch["name_original"]
    address_full = None
    lat, lng = None, None
    rating_score, rating_count = None, None
    ld_items: list[ScrapedMenuItem] = []

    for blk in extracted.get("ldBlocks") or []:
        if not isinstance(blk, dict):
            continue
        if blk.get("@type") in ("Restaurant", "FoodEstablishment", "LocalBusiness"):
            store_name = blk.get("name") or store_name
            addr = blk.get("address") or {}
            if isinstance(addr, dict):
                parts = [addr.get("streetAddress"), addr.get("addressLocality"), addr.get("addressRegion"), addr.get("postalCode")]
                address_full = ", ".join([str(p) for p in parts if p]) or address_full
            geo = blk.get("geo") or {}
            if isinstance(geo, dict) and geo.get("latitude") and geo.get("longitude"):
                lat, lng = float(geo["latitude"]), float(geo["longitude"])
            agg = blk.get("aggregateRating") or {}
            if isinstance(agg, dict):
                if agg.get("ratingValue") is not None:
                    rating_score = Decimal(str(agg["ratingValue"])).quantize(Decimal("0.01"))
                if agg.get("ratingCount") is not None:
                    rating_count = int(agg["ratingCount"])
            menu_obj = blk.get("hasMenu") or {}
            for sec in (menu_obj.get("hasMenuSection") or []) if isinstance(menu_obj, dict) else []:
                sec_name = sec.get("name") if isinstance(sec, dict) else None
                for mi in (sec.get("hasMenuItem") or []) if isinstance(sec, dict) else []:
                    if not isinstance(mi, dict) or not mi.get("name"):
                        continue
                    offers = mi.get("offers") or {}
                    price = parse_aud_price(offers.get("price") if isinstance(offers, dict) else None)
                    ld_items.append(
                        ScrapedMenuItem(
                            name_original=str(mi["name"]).strip(),
                            category_name=sec_name,
                            description=mi.get("description"),
                            base_price=price,
                            availability_evidence_type="LISTED_ON_MENU",
                        )
                    )

    dom_items_map: dict[str, ScrapedMenuItem] = {}
    for di in extracted.get("items") or []:
        item = ScrapedMenuItem(
            name_original=di["name"],
            category_name=di.get("cat"),
            description=di.get("descLine"),
            base_price=parse_aud_price(di.get("priceText")),
            image_url=di.get("img"),
            rating=_parse_ubereats_item_rating(di.get("ratingLine")),
        )
        dom_items_map[item.name_original.lower()] = item

    menu_items: list[ScrapedMenuItem] = list(dom_items_map.values())
    for ldi in ld_items:
        if ldi.name_original.lower() not in dom_items_map:
            menu_items.append(ldi)

    body_txt = extracted.get("bodyText") or ""
    if rating_score is None:
        m_sr = re.search(r"\b([1-5]\.\d)\s*\((\d[\d,]*\+?)\)", body_txt)
        if m_sr:
            rating_score = Decimal(m_sr.group(1)).quantize(Decimal("0.01"))
            rating_count = parse_int_from_text(m_sr.group(2))

    deliv_fee_text = None
    deliv_fee_dec = None
    m_df = re.search(r"((?:A?\$[\d.]+|Free)\s+[Dd]elivery\s+[Ff]ee)", body_txt)
    if m_df:
        deliv_fee_text = m_df.group(1)
        deliv_fee_dec = Decimal("0.00") if "free" in deliv_fee_text.lower() else parse_aud_price(deliv_fee_text)

    # Check if Uber Eats store has Reviews button/section
    reviews: list[ScrapedReview] = []
    try:
        rev_btn = page.locator('a:has-text("Reviews"), button:has-text("Reviews"), button:has-text("ratings")')
        if await rev_btn.count() > 0:
            await rev_btn.first.click(timeout=2500)
            await page.wait_for_timeout(1800)
    except Exception:
        pass
    raw_revs = await page.evaluate(
        """(maxCount) => {
            const out = [];
            const seen = new Set();
            document.querySelectorAll('[data-testid*="review"], div[role="dialog"] li, article').forEach(el => {
                const t = (el.innerText || '').trim();
                if (t.length < 15 || t.length > 1200 || seen.has(t)) return;
                if (!/\\b(ago|202\\d|star|ordered|tasty|delicious|good|food|great|fresh|hot|cold|portion)\\b/i.test(t)) return;
                seen.add(t);
                out.push(t);
            });
            return out.slice(0, maxCount);
        }""",
        cfg.max_reviews_per_platform,
    )
    for rt in raw_revs:
        # Parse Uber Eats review format: '"Text"\n•\nAuthor Name\n•\n15/02/24'
        parts = [p.strip(' \n\t\xa0•"') for p in re.split(r"\s*•\s*", rt) if p.strip(' \n\t\xa0•"')]
        body_text = parts[0] if parts else rt
        author_name = parts[1][:100] if len(parts) >= 2 else None
        rel_date = parts[2][:64] if len(parts) >= 3 else None
        reviews.append(
            ScrapedReview(
                external_review_id=hashlib.sha256(f"ue:{store_url}:{body_text[:200]}".encode()).hexdigest()[:32],
                author_name=author_name,
                review_text=body_text,
                published_relative=rel_date,
            )
        )

    menu_images: list[ScrapedMenuImage] = []
    if len(menu_items) == 0:
        for idx, im in enumerate(extracted.get("imgs") or []):
            stored = download_menu_image(
                url=im["src"],
                channel="UBER_EATS",
                branch_id=branch["branch_id"],
                branch_name=store_name,
                image_category="MENU",
                caption=im.get("alt") or "Uber Eats image",
                sort_order=idx,
                cfg=cfg,
                client=http_client,
            )
            if stored:
                menu_images.append(stored)

    m_slug = re.search(r"/store/([^/?#]+(?:/[^/?#]+)?)", store_url)
    ext_id = m_slug.group(1) if m_slug else hashlib.sha256(store_url.encode()).hexdigest()[:24]

    match_res = match_store_to_branch(store_name, address_full, lat, lng, [branch])
    return ScrapedPlace(
        platform="UBER_EATS",
        fulfillment_type="DELIVERY",
        external_id=ext_id,
        external_url=store_url,
        name_original=store_name,
        address_full=address_full,
        area_id=cfg.area_id,
        suburb=cfg.suburb,
        state=cfg.state,
        postcode=cfg.postcode,
        latitude=Decimal(f"{lat:.7f}") if lat is not None else None,
        longitude=Decimal(f"{lng:.7f}") if lng is not None else None,
        delivery_status="SUPPORTED",
        delivery_fee=deliv_fee_dec,
        store_rating=ScrapedStoreRating(
            rating_score=rating_score,
            rating_count=rating_count,
            delivery_fee_text=deliv_fee_text,
        )
        if (rating_score is not None or rating_count is not None or deliv_fee_text)
        else None,
        menu_items=menu_items,
        menu_images=menu_images,
        reviews=reviews,
        matched_branch_id=branch["branch_id"],
        match_confidence=match_res.confidence,
        match_review_status=match_res.review_status,
        match_evidence=match_res.evidence,
        observed_at=datetime.now(timezone.utc),
        parser_version="ubereats_playwright_v2",
    )


async def scrape_ubereats_kingsford(
    cfg: ScraperConfig,
    canonical_branches: list[dict[str, Any]] | None = None,
    headless: bool = True,
    user_data_dir: Path | None = None,
    limit: int | None = None,
    resume: bool = True,
    interactive_login_wait: bool = False,
) -> dict[str, Any]:
    """Match and scrape Uber Eats AU menus/ratings/reviews for canonical Kingsford branches."""
    branches = canonical_branches if canonical_branches is not None else _load_canonical_branches_from_disk(cfg)
    if limit is not None:
        branches = branches[:limit]

    out_dir = cfg.processed_data_root / cfg.ubereats_folder / "places"
    out_dir.mkdir(parents=True, exist_ok=True)
    not_found_path = cfg.processed_data_root / cfg.ubereats_folder / "not_found.json"
    not_found_ids: set[str] = set()
    if resume and not_found_path.exists():
        try:
            not_found_ids = set(json.loads(not_found_path.read_text(encoding="utf-8")))
        except Exception:
            not_found_ids = set()

    stats: dict[str, Any] = {
        "platform": "UBER_EATS",
        "total_branches": len(branches),
        "scraped_ok": 0,
        "skipped_checkpoint": 0,
        "not_found": 0,
        "blocked": False,
        "failed": 0,
    }
    if not branches:
        return stats

    async with async_playwright() as p:
        browser, context = await open_browser_context(p, headless=headless, user_data_dir=user_data_dir)
        page = context.pages[0] if context.pages else await context.new_page()
        if interactive_login_wait and not headless:
            await page.goto("https://www.ubereats.com/au", wait_until="domcontentloaded")
            print("\n>>> Please set address to 'Kingsford NSW 2032' in Uber Eats, then press Enter...", flush=True)
            await asyncio.to_thread(input)

        http_client = httpx.Client(timeout=25.0, follow_redirects=True)
        try:
            loc_ok = await _ensure_ubereats_kingsford_location(page, cfg)
            print(f"[UberEats:{cfg.suburb}] Delivery location ready: {loc_ok} (url={page.url[:80]})", flush=True)

            for idx, b in enumerate(branches, 1):
                fname = f"{slugify(b['name_original'], 40)}_{b['branch_id'][:10]}.json"
                target_file = out_dir / fname
                if resume and (target_file.exists() or b["branch_id"] in not_found_ids):
                    stats["skipped_checkpoint"] += 1
                    continue

                direct_url = (b.get("delivery_links") or {}).get("UBER_EATS")
                if direct_url and "/store/" not in direct_url:
                    direct_url = None
                try:
                    store_url = direct_url
                    if not store_url:
                        search_url = f"https://www.ubereats.com/au/search?q={quote_plus(b['name_original'])}"
                        resp = await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
                        await page.wait_for_timeout(3200)
                        await check_for_antibot_block(page, "UBER_EATS", resp.status if resp else None)

                        candidates = await page.eval_on_selector_all(
                            'a[href*="/au/store/"]',
                            """els => {
                                const seen = new Set();
                                const out = [];
                                els.forEach(e => {
                                    const href = e.href;
                                    if (!href || seen.has(href)) return;
                                    seen.add(href);
                                    const txt = (e.innerText || '').trim().split('\\n')[0];
                                    const slugName = (href.match(/\\/store\\/([^\\/]+)/)?.[1] || '').replace(/-/g, ' ');
                                    out.push({text: txt || slugName, slugName, href});
                                });
                                return out.slice(0, 10);
                            }""",
                        )
                        best_url = None
                        best_conf = Decimal("0.000")
                        for c in candidates:
                            mr1 = match_store_to_branch(c["text"], None, None, None, [b])
                            mr2 = match_store_to_branch(c["slugName"], None, None, None, [b])
                            conf = max(mr1.confidence, mr2.confidence)
                            if conf > best_conf:
                                best_conf = conf
                                best_url = c["href"]
                        if best_url and best_conf >= Decimal("0.680"):
                            store_url = best_url

                    if not store_url:
                        stats["not_found"] += 1
                        not_found_ids.add(b["branch_id"])
                        not_found_path.write_text(json.dumps(sorted(not_found_ids), indent=2), encoding="utf-8")
                        print(f"[UberEats {idx}/{len(branches)}] {b['name_original']} -> not found", flush=True)
                        await polite_delay(1.0, 2.0)
                        continue

                    print(f"[UberEats {idx}/{len(branches)}] {b['name_original']} -> {store_url}", flush=True)
                    place = await scrape_ubereats_store_page(page, store_url, b, cfg, http_client)
                    # Geographic guard: reject wrong-suburb match if address/coords clearly outside target suburb
                    dist_m = (place.match_evidence or {}).get("distance_meters")
                    addr_low = (place.address_full or "").lower()
                    target_tokens = (cfg.suburb.lower(), cfg.postcode, *cfg.extra_postcodes)
                    addr_in_suburb = any(tok in addr_low for tok in target_tokens)
                    if (dist_m is not None and dist_m > 800) or (
                        addr_low and not addr_in_suburb and (dist_m is None or dist_m > 350)
                    ):
                        stats["not_found"] += 1
                        not_found_ids.add(b["branch_id"])
                        not_found_path.write_text(json.dumps(sorted(not_found_ids), indent=2), encoding="utf-8")
                        print(f"  -> rejected wrong-suburb match ({place.name_original} @ {place.address_full}, dist={dist_m}m)", flush=True)
                        await polite_delay(1.0, 2.0)
                        continue
                    target_file.write_text(place.model_dump_json(indent=2), encoding="utf-8")
                    stats["scraped_ok"] += 1
                    print(
                        f"  -> OK | rating={place.store_rating.rating_score if place.store_rating else None} | "
                        f"items={len(place.menu_items)} | imgs={len(place.menu_images)} | reviews={len(place.reviews)}",
                        flush=True,
                    )
                except AntiBotBlockedError as blk:
                    stats["blocked"] = True
                    stats["block_error"] = str(blk)
                    print(f"  !! BLOCKED: {blk}. Stopping cleanly without bypassing.", flush=True)
                    break
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"  !! Error on {b['name_original']}: {exc}", flush=True)

                await polite_delay(cfg.min_delay_seconds, cfg.max_delay_seconds)
        finally:
            http_client.close()
            await context.close()
            if browser is not None:
                await browser.close()

    return stats

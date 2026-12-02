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
from .ubereats import _load_canonical_branches_from_disk


def _parse_doordash_item_rating(text: str | None) -> ScrapedItemRating | None:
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


async def _ensure_doordash_kingsford_address(page: Page) -> None:
    """Set DoorDash delivery address to Kingsford NSW 2032 if 'Your Address' prompt is visible."""
    try:
        addr_btn = page.locator('button:has-text("Your Address"), [data-testid="addressTextButton"]')
        if await addr_btn.count() > 0:
            await addr_btn.first.click(timeout=3000)
            await page.wait_for_timeout(1500)
            inp = page.locator('input[placeholder*="address" i], input[aria-label*="address" i]').first
            if await inp.count() > 0:
                await inp.fill("450 Anzac Parade, Kingsford NSW 2032")
                await page.wait_for_timeout(1800)
                opt = page.locator('[role="option"], [data-testid*="AddressAutocomplete"]').first
                if await opt.count() > 0:
                    await opt.click()
                    await page.wait_for_timeout(1200)
                save_btn = page.locator('button:has-text("Save")')
                if await save_btn.count() > 0:
                    await save_btn.first.click()
                    await page.wait_for_timeout(2500)
    except Exception:
        pass


async def discover_doordash_kingsford_listing(page: Page) -> list[dict[str, str]]:
    """Read the public DoorDash Kingsford listing page."""
    url = "https://www.doordash.com/en-AU/food-delivery/kingsford-nsw-restaurants/"
    resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
    await page.wait_for_timeout(3000)
    await check_for_antibot_block(page, "DOORDASH", resp.status if resp else None)

    for _ in range(6):
        await page.evaluate("window.scrollBy(0, 1400)")
        await page.wait_for_timeout(500)

    stores = await page.eval_on_selector_all(
        'a[href*="/store/"]',
        """els => {
            const seen = new Set();
            const out = [];
            els.forEach(e => {
                const href = e.href;
                if (!href || seen.has(href)) return;
                seen.add(href);
                const lines = (e.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
                const slug = (href.match(/\\/store\\/([^\\/]+)/)?.[1] || '').replace(/-/g, ' ');
                out.push({name: lines[0] || slug, slug, summary: lines.join(' | ').slice(0, 220), href});
            });
            return out;
        }""",
    )
    return stores


async def scrape_doordash_store_page(
    page: Page,
    store_url: str,
    branch: dict[str, Any],
    cfg: ScraperConfig,
    http_client: httpx.Client,
) -> ScrapedPlace:
    resp = await page.goto(store_url, wait_until="domcontentloaded", timeout=35000)
    await page.wait_for_timeout(3500)
    await check_for_antibot_block(page, "DOORDASH", resp.status if resp else None)

    # Scroll through full menu so lazy categories hydrate
    for _ in range(10):
        await page.evaluate("window.scrollBy(0, 1400)")
        await page.wait_for_timeout(450)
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
            // DoorDash renders menu item cards with data-anchor-id="MenuItem" or clickable item containers
            const cards = document.querySelectorAll('[data-anchor-id="MenuItem"], [data-testid="MenuItem"], div[role="button"]');
            cards.forEach(card => {
                const txt = (card.innerText || '').trim();
                if (!txt || txt.length > 750 || !/A?\\$\\d/.test(txt)) return;
                const lines = txt.split('\\n').map(s => s.trim()).filter(l => l && l !== '•');
                const priceIdx = lines.findIndex(l => /^A?\\$\\d+(?:\\.\\d{1,2})?$/.test(l));
                if (priceIdx <= 0) return;
                const name = lines[0];
                if (!name || name.length > 150 || /terms apply|earn a\\$|delivery fee/i.test(name)) return;
                if (seen.has(name.toLowerCase())) return;
                seen.add(name.toLowerCase());
                const priceText = lines[priceIdx];
                const rest = lines.slice(1).filter((_, i) => i + 1 !== priceIdx);
                const ratingParts = rest.filter(l => /\\d+%|most liked|popular|best seller/i.test(l));
                const ratingLine = ratingParts.length ? ratingParts.join(' · ') : null;
                const descLine = rest.find(l => !ratingParts.includes(l) && l.length > 10 && !/^\\+$/.test(l)) || null;
                const img = card.querySelector('img')?.src || null;
                let cat = null;
                const sec = card.closest('[data-anchor-id="MenuCategory"], section');
                if (sec) {
                    const h = sec.querySelector('h2, h3');
                    if (h && h.innerText) cat = h.innerText.trim();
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
    price_level = None
    reviews: list[ScrapedReview] = []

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

    # Fallback parse store rating & price tier from header text (e.g. "4.6\n(200+)\n•\n$$")
    body_txt = extracted.get("bodyText") or ""
    if rating_score is None:
        m_sr = re.search(r"\b([1-5]\.\d)\s*\n?\s*\((\d[\d,]*\+?)\)", body_txt)
        if m_sr:
            rating_score = Decimal(m_sr.group(1)).quantize(Decimal("0.01"))
            rating_count = parse_int_from_text(m_sr.group(2))
    m_pl = re.search(r"•\s*(\${1,4})\s*•", body_txt)
    if m_pl:
        price_level = m_pl.group(1)

    menu_items: list[ScrapedMenuItem] = []
    for di in extracted.get("items") or []:
        menu_items.append(
            ScrapedMenuItem(
                name_original=di["name"],
                category_name=di.get("cat"),
                description=di.get("descLine"),
                base_price=parse_aud_price(di.get("priceText")),
                image_url=di.get("img"),
                rating=_parse_doordash_item_rating(di.get("ratingLine")),
            )
        )

    # Extract Reviews by clicking "Reviews" section/button on DoorDash store page
    try:
        rev_btn = page.locator('button:has-text("Reviews"), a:has-text("Reviews"), [data-anchor-id="Reviews"]')
        if await rev_btn.count() > 0:
            await rev_btn.first.click(timeout=2500)
            await page.wait_for_timeout(1800)
    except Exception:
        pass

    raw_revs = await page.evaluate(
        """(maxCount) => {
            const out = [];
            const seen = new Set();
            document.querySelectorAll('[data-testid*="review" i], [data-anchor-id*="Review" i], div[role="dialog"] section, article').forEach(el => {
                const txt = (el.innerText || '').trim();
                if (txt.length < 20 || txt.length > 1500 || seen.has(txt)) return;
                if (!/\\b(ago|202\\d|ordered|rating|verified|great|good|delicious|tasty|fresh|food|service)\\b/i.test(txt)) return;
                seen.add(txt);
                const lines = txt.split('\\n').map(s => s.trim()).filter(Boolean);
                const starAria = el.querySelector('[aria-label*="star" i]')?.getAttribute('aria-label') || null;
                out.push({author: lines[0] || null, text: txt, starAria});
            });
            return out.slice(0, maxCount);
        }""",
        cfg.max_reviews_per_platform,
    )
    for rr in raw_revs:
        r_score = None
        if rr.get("starAria"):
            ms = re.search(r"(\d+(?:\.\d+)?)", rr["starAria"])
            if ms:
                r_score = Decimal(ms.group(1)).quantize(Decimal("0.01"))
        reviews.append(
            ScrapedReview(
                external_review_id=hashlib.sha256(f"dd:{store_url}:{rr['text'][:200]}".encode()).hexdigest()[:32],
                author_name=(rr.get("author") or "")[:100] or None,
                rating_score=r_score,
                review_text=rr["text"],
            )
        )

    menu_images: list[ScrapedMenuImage] = []
    if len(menu_items) == 0:
        for idx, im in enumerate(extracted.get("imgs") or []):
            stored = download_menu_image(
                url=im["src"],
                channel="DOORDASH",
                branch_id=branch["branch_id"],
                branch_name=store_name,
                image_category="MENU",
                caption=im.get("alt") or "DoorDash menu image",
                sort_order=idx,
                cfg=cfg,
                client=http_client,
            )
            if stored:
                menu_images.append(stored)

    m_id = re.search(r"/store/([^/?#]+)", store_url)
    ext_id = m_id.group(1) if m_id else hashlib.sha256(store_url.encode()).hexdigest()[:24]
    match_res = match_store_to_branch(store_name, address_full, lat, lng, [branch])

    return ScrapedPlace(
        platform="DOORDASH",
        fulfillment_type="DELIVERY",
        external_id=ext_id,
        external_url=store_url,
        name_original=store_name,
        address_full=address_full,
        latitude=Decimal(f"{lat:.7f}") if lat is not None else None,
        longitude=Decimal(f"{lng:.7f}") if lng is not None else None,
        delivery_status="SUPPORTED",
        price_level=price_level,
        store_rating=ScrapedStoreRating(
            rating_score=rating_score,
            rating_count=rating_count,
            price_level=price_level,
        )
        if (rating_score is not None or rating_count is not None)
        else None,
        menu_items=menu_items,
        menu_images=menu_images,
        reviews=reviews,
        matched_branch_id=branch["branch_id"],
        match_confidence=match_res.confidence,
        match_review_status=match_res.review_status,
        match_evidence=match_res.evidence,
        observed_at=datetime.now(timezone.utc),
        parser_version="doordash_playwright_v2",
    )


async def scrape_doordash_kingsford(
    cfg: ScraperConfig,
    canonical_branches: list[dict[str, Any]] | None = None,
    headless: bool = True,
    user_data_dir: Path | None = None,
    limit: int | None = None,
    resume: bool = True,
    interactive_login_wait: bool = False,
) -> dict[str, Any]:
    """Match and scrape DoorDash AU menus/ratings/reviews for canonical Kingsford branches."""
    branches = canonical_branches if canonical_branches is not None else _load_canonical_branches_from_disk(cfg)
    if limit is not None:
        branches = branches[:limit]

    out_dir = cfg.processed_data_root / "doordash" / "places"
    out_dir.mkdir(parents=True, exist_ok=True)
    not_found_path = cfg.processed_data_root / "doordash" / "not_found.json"
    not_found_ids: set[str] = set()
    if resume and not_found_path.exists():
        try:
            not_found_ids = set(json.loads(not_found_path.read_text(encoding="utf-8")))
        except Exception:
            not_found_ids = set()

    stats: dict[str, Any] = {
        "platform": "DOORDASH",
        "total_branches": len(branches),
        "listing_discovered": 0,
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
            await page.goto("https://www.doordash.com/en-AU/food-delivery/kingsford-nsw-restaurants/", wait_until="domcontentloaded")
            print("\n>>> Please complete any DoorDash verification, then press Enter...", flush=True)
            await asyncio.to_thread(input)

        http_client = httpx.Client(timeout=25.0, follow_redirects=True)
        try:
            listing_map: dict[str, str] = {}
            try:
                dd_stores = await discover_doordash_kingsford_listing(page)
                stats["listing_discovered"] = len(dd_stores)
                (cfg.processed_data_root / "doordash" / "discovered_listing.json").write_text(
                    json.dumps(dd_stores, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                for s in dd_stores:
                    mr = match_store_to_branch(s["name"], None, None, None, branches)
                    if mr.branch_id and mr.confidence >= Decimal("0.720"):
                        listing_map[mr.branch_id] = s["href"]
            except AntiBotBlockedError as blk:
                stats["blocked"] = True
                stats["block_error"] = str(blk)
                return stats

            await _ensure_doordash_kingsford_address(page)

            for idx, b in enumerate(branches, 1):
                fname = f"{slugify(b['name_original'], 40)}_{b['branch_id'][:10]}.json"
                target_file = out_dir / fname
                if resume and (target_file.exists() or b["branch_id"] in not_found_ids):
                    stats["skipped_checkpoint"] += 1
                    continue

                store_url = (b.get("delivery_links") or {}).get("DOORDASH") or listing_map.get(b["branch_id"])
                if not store_url:
                    try:
                        s_url = f"https://www.doordash.com/en-AU/search/store/{quote_plus(b['name_original'] + ' Kingsford')}/"
                        resp = await page.goto(s_url, wait_until="domcontentloaded", timeout=30000)
                        await page.wait_for_timeout(3000)
                        await check_for_antibot_block(page, "DOORDASH", resp.status if resp else None)
                        cands = await page.eval_on_selector_all(
                            'a[href*="/store/"]',
                            """els => {
                                const seen = new Set();
                                const out = [];
                                els.forEach(e => {
                                    const href = e.href;
                                    if (!href || seen.has(href)) return;
                                    seen.add(href);
                                    const name = (e.innerText || '').split('\\n')[0].trim();
                                    const slug = (href.match(/\\/store\\/([^\\/]+)/)?.[1] || '').replace(/-/g, ' ');
                                    out.push({name: name || slug, slug, href});
                                });
                                return out.slice(0, 8);
                            }""",
                        )
                        best_conf = Decimal("0.000")
                        for c in cands:
                            mr1 = match_store_to_branch(c["name"], None, None, None, [b])
                            mr2 = match_store_to_branch(c["slug"], None, None, None, [b])
                            conf = max(mr1.confidence, mr2.confidence)
                            if conf > best_conf and conf >= Decimal("0.700"):
                                best_conf = conf
                                store_url = c["href"]
                    except AntiBotBlockedError as blk:
                        stats["blocked"] = True
                        stats["block_error"] = str(blk)
                        break

                if not store_url:
                    stats["not_found"] += 1
                    not_found_ids.add(b["branch_id"])
                    not_found_path.write_text(json.dumps(sorted(not_found_ids), indent=2), encoding="utf-8")
                    print(f"[DoorDash {idx}/{len(branches)}] {b['name_original']} -> not found", flush=True)
                    await polite_delay(1.0, 2.0)
                    continue

                print(f"[DoorDash {idx}/{len(branches)}] {b['name_original']} -> {store_url}", flush=True)
                try:
                    place = await scrape_doordash_store_page(page, store_url, b, cfg, http_client)
                    dist_m = (place.match_evidence or {}).get("distance_meters")
                    addr_low = (place.address_full or "").lower()
                    slug_low = store_url.lower()
                    wrong_suburb_slug = any(
                        sub in slug_low
                        for sub in ("-parramatta-", "-chatswood-", "-hurstville-", "-burwood-", "-strathfield-", "-eastwood-", "-cabramatta-", "-melbourne-", "-brisbane-", "-perth-", "-adelaide-")
                    )
                    if wrong_suburb_slug or (dist_m is not None and dist_m > 800) or (
                        addr_low and "kingsford" not in addr_low and "2032" not in addr_low and (dist_m is None or dist_m > 350)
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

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
from ..filters import classify_venue, is_in_kingsford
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

def build_discovery_queries(cfg: ScraperConfig) -> list[str]:
    sub = cfg.suburb
    pc = cfg.postcode
    base = [
        f"restaurants in {sub} NSW {pc}",
        f"Chinese restaurant {sub} NSW {pc}",
        f"Indonesian restaurant {sub} NSW {pc}",
        f"Malaysian food {sub} NSW {pc}",
        f"Thai restaurant {sub} NSW {pc}",
        f"Japanese restaurant {sub} NSW {pc}",
        f"Korean food {sub} NSW {pc}",
        f"Vietnamese restaurant {sub} NSW {pc}",
        f"Indian restaurant {sub} NSW {pc}",
        f"noodles dumplings hot pot {sub} NSW {pc}",
        f"bbq grill malatang {sub} NSW {pc}",
        f"pizza burger kebab chicken {sub} NSW {pc}",
        f"fast food takeaway {sub} NSW {pc}",
        f"Anzac Parade {sub} NSW {pc} restaurant",
        f"dinner lunch {sub} NSW {pc}",
    ]
    if sub.lower() == "kingsford":
        base.append("Meeks Street Gardeners Road Kingsford NSW 2032 restaurant")
    elif sub.lower() == "kensington":
        base.extend(
            [
                "UNSW Kensington restaurant",
                "UNSW Sydney food court restaurant",
                "Todman Avenue Kensington NSW 2033 restaurant",
                "Doncaster Avenue Kensington NSW 2033 restaurant",
                "High Street Kensington NSW 2033 restaurant",
                "Italian Mexican Middle Eastern restaurant Kensington NSW 2033",
            ]
        )
    return base


KINGSFORD_DISCOVERY_QUERIES = build_discovery_queries(ScraperConfig())


def extract_gmaps_place_id_and_coords(url: str) -> tuple[str, float | None, float | None]:
    """Extract stable hex place ID (!1s0x...:0x...) and coordinates (!3d...!4d...) from Google Maps URL."""
    place_id = None
    m_id = re.search(r"!1s(0x[0-9a-fA-F]+:0x[0-9a-fA-F]+)", url)
    if m_id:
        place_id = m_id.group(1).lower()
    else:
        m_cid = re.search(r"cid=(\d+)", url)
        if m_cid:
            place_id = f"cid:{m_cid.group(1)}"
        else:
            place_id = "url:" + hashlib.sha256(url.split("?")[0].encode("utf-8")).hexdigest()[:24]

    lat, lng = None, None
    m_coords = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", url)
    if m_coords:
        lat, lng = float(m_coords.group(1)), float(m_coords.group(2))
    else:
        m_at = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+),", url)
        if m_at:
            lat, lng = float(m_at.group(1)), float(m_at.group(2))
    return place_id, lat, lng


async def _dismiss_consent_if_present(page: Page) -> None:
    try:
        btn = page.locator("button:has-text('Accept all'), button:has-text('Reject all')")
        if await btn.count() > 0:
            await btn.first.click(timeout=3000)
            await page.wait_for_timeout(1500)
    except Exception:
        pass


async def discover_kingsford_places(
    cfg: ScraperConfig,
    headless: bool = True,
    user_data_dir: Path | None = None,
    queries: list[str] | None = None,
) -> dict[str, Any]:
    """Discover all candidate meal restaurants in cfg.suburb from Google Maps."""
    out_dir = cfg.processed_data_root / cfg.gmaps_folder
    out_dir.mkdir(parents=True, exist_ok=True)
    discovered_path = out_dir / "discovered_places.json"
    excluded_path = out_dir / "excluded_discovery.json"

    queries = queries or build_discovery_queries(cfg)
    raw_candidates: dict[str, dict[str, Any]] = {}

    async with async_playwright() as p:
        browser, context = await open_browser_context(p, headless=headless, user_data_dir=user_data_dir)
        page = await context.new_page()
        try:
            for qi, q in enumerate(queries, 1):
                url = (
                    f"https://www.google.com/maps/search/{quote_plus(q)}"
                    f"/@{cfg.center_lat},{cfg.center_lng},15z?hl=en"
                )
                print(f"[GMaps Discover {qi}/{len(queries)}] Query: {q}", flush=True)
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
                await page.wait_for_timeout(3200)
                await _dismiss_consent_if_present(page)
                await check_for_antibot_block(page, "GOOGLE_MAPS", resp.status if resp else None)

                # If Google redirected straight to a single place page
                if "/maps/place/" in page.url and await page.locator('div[role="feed"]').count() == 0:
                    pid, lat, lng = extract_gmaps_place_id_and_coords(page.url)
                    h1 = await page.locator("h1.DUwDvf").inner_text() if await page.locator("h1.DUwDvf").count() else q
                    raw_candidates.setdefault(
                        pid,
                        {
                            "external_id": pid,
                            "name": h1.strip(),
                            "url": page.url.split("?")[0] + "?hl=en",
                            "lat": lat,
                            "lng": lng,
                            "card_category": None,
                            "card_text": "",
                            "queries": [],
                        },
                    )["queries"].append(q)
                    await polite_delay(cfg.min_delay_seconds, cfg.max_delay_seconds)
                    continue

                # Scroll the feed to collect all cards for this query
                stagnant = 0
                prev_cnt = 0
                for _ in range(25):
                    cur_cnt = await page.locator('a[href*="/maps/place/"]').count()
                    if cur_cnt == prev_cnt:
                        stagnant += 1
                    else:
                        stagnant = 0
                        prev_cnt = cur_cnt
                    if await page.locator("text=You've reached the end of the list").count() > 0:
                        break
                    if stagnant >= 4:
                        break
                    await page.evaluate(
                        """() => {
                            const feed = document.querySelector('div[role="feed"]');
                            if (feed) feed.scrollTop = feed.scrollHeight;
                        }"""
                    )
                    await page.wait_for_timeout(900)

                cards = await page.evaluate(
                    """() => {
                        const out = [];
                        const seenHref = new Set();
                        const rows = document.querySelectorAll('div[role="feed"] > div');
                        const anchors = rows.length > 0
                            ? [...rows].map(r => ({row: r, a: r.querySelector('a[href*="/maps/place/"]')})).filter(x => x.a)
                            : [...document.querySelectorAll('a[href*="/maps/place/"]')].map(a => ({row: a.closest('div.Nv2PK') || a.parentElement, a}));
                        for (const {row, a} of anchors) {
                            const href = a.href;
                            if (!href || seenHref.has(href)) continue;
                            seenHref.add(href);
                            const name = (a.getAttribute('aria-label') || a.innerText || '').trim();
                            if (!name) continue;
                            const txt = (row ? row.innerText : a.innerText || '').trim();
                            const lines = txt.split('\\n').map(s => s.trim()).filter(Boolean);
                            let cardCat = null;
                            let cardAddr = null;
                            for (const ln of lines) {
                                if (ln.includes(' · ') && !ln.startsWith('Open') && !ln.startsWith('Closed') && !ln.includes('reviews')) {
                                    const parts = ln.split(' · ').map(x => x.trim());
                                    if (parts[0] && !/^[\\d.]+$/.test(parts[0]) && !/^\\$/.test(parts[0])) {
                                        cardCat = parts[0];
                                    }
                                    if (parts.length > 1) {
                                        cardAddr = parts.slice(1).join(' · ');
                                    }
                                    break;
                                }
                            }
                            out.push({name, href, cardCat, cardAddr, text: txt.slice(0, 350)});
                        }
                        return out;
                    }"""
                )
                print(f"  -> found {len(cards)} cards (total unique raw so far: {len(raw_candidates)})", flush=True)
                for c in cards:
                    href = c["href"]
                    pid, lat, lng = extract_gmaps_place_id_and_coords(href)
                    if pid not in raw_candidates:
                        raw_candidates[pid] = {
                            "external_id": pid,
                            "name": c["name"],
                            "url": href.split("?")[0] + "?hl=en",
                            "lat": lat,
                            "lng": lng,
                            "card_category": c["cardCat"],
                            "card_address": c["cardAddr"],
                            "card_text": c["text"],
                            "queries": [q],
                        }
                    else:
                        if q not in raw_candidates[pid]["queries"]:
                            raw_candidates[pid]["queries"].append(q)
                        if not raw_candidates[pid].get("card_category") and c["cardCat"]:
                            raw_candidates[pid]["card_category"] = c["cardCat"]

                await polite_delay(cfg.min_delay_seconds, cfg.max_delay_seconds)
        finally:
            await context.close()
            if browser is not None:
                await browser.close()

    # Pre-filter by generous Kingsford bounding box + user A3 venue exclusions
    # (Final exact address & category verification happens again on each place page!)
    kept: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for rec in sorted(raw_candidates.values(), key=lambda x: (x["name"] or "").lower()):
        lat, lng = rec.get("lat"), rec.get("lng")
        # Loose bbox pre-filter so we don't waste time visiting Randwick/Maroubra/CBD places far away
        if lat is not None and lng is not None:
            if not (cfg.bbox_min_lat <= lat <= cfg.bbox_max_lat and cfg.bbox_min_lng <= lng <= cfg.bbox_max_lng):
                excluded.append({**rec, "exclusion_reason": f"outside_kingsford_search_bbox:({lat:.5f},{lng:.5f})"})
                continue

        decision = classify_venue(rec["name"], rec.get("card_category"), [])
        if not decision.keep:
            excluded.append({**rec, "exclusion_reason": decision.reason})
            continue

        rec["prelim_venue_type"] = decision.venue_type
        rec["prelim_cuisine_tags"] = list(decision.cuisine_tags)
        kept.append(rec)

    discovered_path.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")
    excluded_path.write_text(json.dumps(excluded, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "total_raw": len(raw_candidates),
        "kept_candidates": len(kept),
        "excluded_at_discovery": len(excluded),
        "discovered_path": str(discovered_path),
        "excluded_path": str(excluded_path),
    }


def _parse_gmaps_menu_text(menu_text: str, forced_category: str | None = None) -> list[ScrapedMenuItem]:
    """Parse structured menu items (with AUD prices and descriptions) from Google Maps Menu tab text."""
    lines = [ln.strip() for ln in menu_text.splitlines() if ln.strip()]
    items: list[ScrapedMenuItem] = []
    skip_words = {
        "menu", "overview", "reviews", "about", "highlights", "full menu",
        "popular dishes", "all", "see more", "show more", "add photo",
        "photos", "menu highlights", "get pickup or delivery", "see menus and fees",
        "order online", "popular", "you're seeing a limited view of google maps. see more",
    }
    price_re = re.compile(r"^(?:A\$|AU\$|\$)\s*(\d+(?:\.\d{1,2})?)$")
    inline_price_re = re.compile(r"(.+?)\s+(?:A\$|AU\$|\$)\s*(\d+(?:\.\d{1,2})?)$")
    mention_re = re.compile(r"^(\d+)\s+(?:reviews?|photos?|mentions?)$", re.I)

    # Start parsing after "Order online" or "See menus and fees" if present when forced_category is active
    start_idx = 0
    if forced_category:
        for idx_l, ln in enumerate(lines):
            if ln.lower() in ("order online", "see menus and fees"):
                start_idx = idx_l + 1

    current_cat: str | None = forced_category
    i = start_idx
    seen_names: set[str] = set()
    while i < len(lines):
        ln = lines[i]
        low = ln.lower()
        if low in skip_words or (0xE000 <= ord(ln[0]) <= 0xF8FF) or len(ln) <= 1:
            i += 1
            continue

        # Pattern 1: "Dish Name  $18.50" on same line
        m_inline = inline_price_re.match(ln)
        if m_inline:
            name = m_inline.group(1).strip(" -·•")
            price = parse_aud_price(m_inline.group(2))
            if name and len(name) >= 2 and name.lower() not in seen_names:
                seen_names.add(name.lower())
                items.append(
                    ScrapedMenuItem(
                        name_original=name,
                        category_name=current_cat,
                        base_price=price,
                        availability_evidence_type="LISTED_ON_MENU",
                    )
                )
            i += 1
            continue

        # Pattern 2: Dish name followed on next line by price "$18.50"
        if i + 1 < len(lines) and price_re.match(lines[i + 1]):
            name = ln
            price = parse_aud_price(lines[i + 1])
            desc = None
            if i + 2 < len(lines) and not price_re.match(lines[i + 2]) and len(lines[i + 2]) > 15:
                if not mention_re.match(lines[i + 2]) and lines[i + 2].lower() not in skip_words:
                    # Only treat next line as description if the line after that isn't a price
                    if not (i + 3 < len(lines) and price_re.match(lines[i + 3])):
                        desc = lines[i + 2]
                        i += 1
            if name.lower() not in seen_names and not price_re.match(name):
                seen_names.add(name.lower())
                items.append(
                    ScrapedMenuItem(
                        name_original=name,
                        category_name=current_cat,
                        description=desc,
                        base_price=price,
                        availability_evidence_type="LISTED_ON_MENU",
                    )
                )
            i += 2
            continue

        # Pattern 3: Dish name -> description -> price "$27.90" (exact Ros Niyom / Google Menu format!)
        if (
            i + 2 < len(lines)
            and price_re.match(lines[i + 2])
            and not price_re.match(lines[i + 1])
            and lines[i + 1].lower() not in skip_words
            and len(lines[i + 1]) <= 320
        ):
            name = ln
            desc = lines[i + 1]
            price = parse_aud_price(lines[i + 2])
            if name.lower() not in seen_names and not price_re.match(name):
                seen_names.add(name.lower())
                items.append(
                    ScrapedMenuItem(
                        name_original=name,
                        category_name=current_cat,
                        description=desc,
                        base_price=price,
                        availability_evidence_type="LISTED_ON_MENU",
                    )
                )
            i += 3
            continue

        # Pattern 4: Popular dish card ("Dish Name" followed by "12 photos · 24 reviews")
        if i + 1 < len(lines) and re.search(r"\b\d+\s+(?:review|photo)", lines[i + 1], re.I):
            name = ln
            m_rc = re.search(r"(\d+)\s+review", lines[i + 1], re.I)
            rc = int(m_rc.group(1)) if m_rc else None
            if name.lower() not in seen_names and len(name) <= 100:
                seen_names.add(name.lower())
                items.append(
                    ScrapedMenuItem(
                        name_original=name,
                        category_name=current_cat or "Popular dishes",
                        base_price=None,
                        rating=ScrapedItemRating(
                            rating_count=rc,
                            popularity_badge="Popular on Google Maps",
                            raw_rating_text=lines[i + 1],
                        ),
                    )
                )
            i += 2
            continue

        if not forced_category and len(ln) <= 45 and not any(ch.isdigit() for ch in ln[:3]):
            current_cat = ln
        i += 1

    return items


async def scrape_google_maps_place(
    page: Page,
    candidate: dict[str, Any],
    cfg: ScraperConfig,
    http_client: httpx.Client,
    max_menu_images: int = 12,
) -> tuple[ScrapedPlace | None, str]:
    """Scrape full details, menu/menu-images, store rating, dish highlights, and reviews for one place."""
    url = candidate["url"]
    resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
    await page.wait_for_timeout(3200)
    await _dismiss_consent_if_present(page)
    await check_for_antibot_block(page, "GOOGLE_MAPS", resp.status if resp else None)

    final_url = page.url
    pid, lat, lng = extract_gmaps_place_id_and_coords(final_url)
    if lat is None:
        lat = candidate.get("lat")
    if lng is None:
        lng = candidate.get("lng")

    name = candidate.get("name") or ""
    if await page.locator("h1.DUwDvf").count() > 0:
        name = (await page.locator("h1.DUwDvf").first.inner_text()).strip()
    if not name:
        return None, "missing_name"

    # Extract core Overview facts
    overview_data = await page.evaluate(
        """() => {
            const main = document.querySelector('div[role="main"]');
            const text = main ? main.innerText : '';
            const limitedView = /limited view of google maps/i.test(text);

            const cleanBtnText = (sel) => {
                const el = document.querySelector(sel);
                if (!el) return null;
                const aria = el.getAttribute('aria-label') || '';
                const inner = (el.innerText || '').replace(/[\\uE000-\\uF8FF]/g, '').trim();
                return {aria: aria.trim(), text: inner};
            };

            const addr = cleanBtnText('button[data-item-id="address"]');
            const website = cleanBtnText('a[data-item-id="authority"]');
            const websiteHref = document.querySelector('a[data-item-id="authority"]')?.href || null;
            const menuHref = document.querySelector('a[data-item-id="menu"]')?.href || null;
            const phone = cleanBtnText('button[data-item-id^="phone:"]');
            const cat = document.querySelector('button[jsaction*="category"]')?.innerText?.trim() || null;

            // Store rating & count
            let ratingScore = null;
            let ratingCount = null;
            const f7 = document.querySelector('div.F7nice');
            if (f7) {
                const spans = [...f7.querySelectorAll('span')].map(s => (s.innerText || '').trim()).filter(Boolean);
                for (const s of spans) {
                    if (!ratingScore && /^\\d\\.\\d$/.test(s)) ratingScore = s;
                    if (!ratingCount && /^\\([\\d,]+\\)$/.test(s)) ratingCount = s.replace(/[(),]/g, '');
                }
            }

            // Price level ($1-20, $20-40, $$, etc.)
            let priceLevel = null;
            const headerSpans = [...document.querySelectorAll('div.skqShb span, div.dmRWX span')];
            for (const sp of headerSpans) {
                const t = (sp.getAttribute('aria-label') || sp.innerText || '').trim();
                if (/^\\${1,4}$/.test(t) || /\\$\\d+[–-]\\d+/.test(t) || /price:/i.test(t)) {
                    priceLevel = t.replace(/^Price:\\s*/i, '');
                    break;
                }
            }

            // Business status (check header/top 650 chars only so customer reviews don't false-positive)
            const headerSlice = text.slice(0, 650);
            let businessStatus = 'OPERATIONAL';
            if (/permanently closed/i.test(headerSlice)) businessStatus = 'PERMANENTLY_CLOSED';
            else if (/temporarily closed/i.test(headerSlice)) businessStatus = 'TEMPORARILY_CLOSED';

            // Delivery / Order online links on overview
            const deliveryLinks = {};
            document.querySelectorAll('div[role="main"] a[href]').forEach(a => {
                const h = a.href || '';
                if (/ubereats\\.com/i.test(h)) deliveryLinks.UBER_EATS = h;
                else if (/doordash\\.com/i.test(h)) deliveryLinks.DOORDASH = h;
                else if (/hungrypanda/i.test(h)) deliveryLinks.HUNGRYPANDA = h;
                else if (/menulog/i.test(h)) deliveryLinks.MENULOG = h;
            });

            // Opening hours table if present
            const hours = {};
            document.querySelectorAll('table.eK4R0e tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('td')].map(td => td.innerText.trim());
                if (cells.length >= 2 && cells[0]) hours[cells[0]] = cells[1];
            });

            // Review dish mention chips on Overview
            const dishChips = [];
            document.querySelectorAll('button[jsaction*="reviewTopic"], div[role="main"] button').forEach(b => {
                const aria = b.getAttribute('aria-label') || '';
                const m = aria.match(/(.+?),\\s*mentioned in\\s*(\\d+)\\s*review/i);
                if (m) dishChips.push({topic: m[1].trim(), mentions: parseInt(m[2], 10)});
            });

            return {
                limitedView,
                address: addr ? (addr.text || addr.aria.replace(/^Address:\\s*/i, '')) : null,
                websiteHref,
                menuHref,
                phone: phone ? (phone.text || phone.aria.replace(/^Phone:\\s*/i, '')) : null,
                primaryCategory: cat,
                ratingScore,
                ratingCount,
                priceLevel,
                businessStatus,
                deliveryLinks,
                hours,
                dishChips,
            };
        }"""
    )

    address_full = overview_data.get("address") or candidate.get("card_address")
    primary_category = overview_data.get("primaryCategory") or candidate.get("card_category")

    # Strict final Kingsford verification
    in_kingsford, loc_reason = is_in_kingsford(address_full, lat, lng, cfg)
    if not in_kingsford:
        return None, f"excluded_location:{loc_reason}"

    # Strict final venue-type verification (no cafes/bubble tea/desserts/bakeries)
    decision = classify_venue(name, primary_category, [])
    if not decision.keep:
        return None, f"excluded_venue:{decision.reason}"

    # Skip permanently closed venues
    if overview_data.get("businessStatus") == "PERMANENTLY_CLOSED":
        return None, "excluded_permanently_closed"

    # Try expanding opening hours if not already visible
    opening_hours = overview_data.get("hours") or {}
    if not opening_hours:
        try:
            oh_btn = page.locator('div[role="button"][aria-label*="Hours"], button[data-item-id="oh"], span[aria-label*="Show open hours"]')
            if await oh_btn.count() > 0:
                await oh_btn.first.click(timeout=2000)
                await page.wait_for_timeout(800)
                opening_hours = await page.evaluate(
                    """() => {
                        const h = {};
                        document.querySelectorAll('table.eK4R0e tr').forEach(tr => {
                            const cells = [...tr.querySelectorAll('td')].map(td => td.innerText.trim());
                            if (cells.length >= 2 && cells[0]) h[cells[0]] = cells[1];
                        });
                        return h;
                    }"""
                )
        except Exception:
            pass

    # Check About tab for dine-in / delivery / takeaway service options
    dine_in_status = "UNKNOWN"
    delivery_status = "UNKNOWN"
    pickup_status = "UNKNOWN"
    about_tab = page.locator('button[role="tab"]:has-text("About")')
    if await about_tab.count() > 0:
        try:
            await about_tab.first.click(timeout=3000)
            await page.wait_for_timeout(1200)
            about_text = (await page.locator('div[role="main"]').inner_text()).lower()
            if "no dine-in" in about_text:
                dine_in_status = "UNSUPPORTED"
            elif "dine-in" in about_text:
                dine_in_status = "SUPPORTED"
            if "no delivery" in about_text:
                delivery_status = "UNSUPPORTED"
            elif "delivery" in about_text or overview_data.get("deliveryLinks"):
                delivery_status = "SUPPORTED"
            if "takeaway" in about_text or "takeout" in about_text:
                pickup_status = "SUPPORTED"
        except Exception:
            pass

    # Deterministic preview branch_id for image folder naming
    preview_branch_id = hashlib.sha256(f"GOOGLE_MAPS:{pid}".encode("utf-8")).hexdigest()[:16]

    # Extract Menu (structured category pills + Highlights dish cards AND/OR high-res menu images!)
    menu_items: list[ScrapedMenuItem] = []
    menu_items_by_key: dict[str, ScrapedMenuItem] = {}
    menu_image_urls: list[tuple[str, str]] = []  # (url, caption)

    menu_tab = page.locator('button[role="tab"]:has-text("Menu")')
    if await menu_tab.count() > 0:
        try:
            await menu_tab.first.click(timeout=3000)
            await page.wait_for_timeout(2200)

            # 1. Inspect Overview view of Menu tab: capture Menu photos ("Photo 1 of 12") + Highlights dishes + Category pills
            for _ in range(3):
                await page.evaluate(
                    """() => {
                        const sc = document.querySelector('div[role="main"] div.m6QErb.DxyBCb');
                        if (sc) sc.scrollBy(0, 900);
                    }"""
                )
                await page.wait_for_timeout(450)
            await page.evaluate(
                """() => {
                    const sc = document.querySelector('div[role="main"] div.m6QErb.DxyBCb');
                    if (sc) sc.scrollTop = 0;
                }"""
            )
            await page.wait_for_timeout(400)

            menu_dom = await page.evaluate(
                """() => {
                    const main = document.querySelector('div[role="main"]');
                    const menuPhotos = [];
                    const highlightDishes = [];
                    const categoryPills = [];
                    const seenPills = new Set();

                    // Menu photos ("Photo 1 of 12") vs Highlight dish cards (aria-label = dish name)
                    main.querySelectorAll('button').forEach(b => {
                        const img = b.querySelector('img[src*="googleusercontent"]');
                        const aria = (b.getAttribute('aria-label') || '').trim();
                        const txt = (b.innerText || '').trim();
                        if (img) {
                            if (/^Photo\\s+\\d+/i.test(aria)) {
                                menuPhotos.push({src: img.src, caption: 'Google Maps Menu ' + aria});
                            } else if (aria && aria.length >= 2 && aria.length <= 120 && !/photo of /i.test(aria)) {
                                highlightDishes.push({
                                    name: aria,
                                    popular: /popular/i.test(txt),
                                    img: img.src,
                                });
                            }
                            return;
                        }
                        // Detect menu category filter pills (buttons that are NOT tabs, NOT action icons)
                        if (b.getAttribute('role') === 'tab') return;
                        if (b.getAttribute('data-item-id')) return;
                        const cleanTxt = txt.replace(/[\\uE000-\\uF8FF]/g, '').trim();
                        if (!cleanTxt || cleanTxt.length < 2 || cleanTxt.length > 42 || cleanTxt.includes('\\n')) return;
                        const low = cleanTxt.toLowerCase();
                        if (['overview', 'menu', 'reviews', 'about', 'order online', 'see menus and fees', 'add photo', 'see all', 'show more', 'popular'].includes(low)) return;
                        if (/^(copy|open|share|save|directions|nearby|send)/i.test(low)) return;
                        // Category pills usually sit in a horizontal chip container near the top of Menu tab
                        const rect = b.getBoundingClientRect();
                        if (rect.width > 20 && rect.height >= 24 && rect.height <= 48 && rect.top < 520 && !seenPills.has(cleanTxt)) {
                            seenPills.add(cleanTxt);
                            categoryPills.push(cleanTxt);
                        }
                    });

                    // Capture external menu link inside Menu tab if present
                    const extMenuHref = main.querySelector('a[href][aria-label*="Menu"], a[href*="order."], a[href*="menu"]')?.href || null;

                    return {menuPhotos, highlightDishes, categoryPills, extMenuHref, text: main.innerText || ''};
                }"""
            )

            if menu_dom.get("extMenuHref") and not overview_data.get("menuHref"):
                overview_data["menuHref"] = menu_dom["extMenuHref"]

            for mp in menu_dom.get("menuPhotos") or []:
                menu_image_urls.append((mp["src"], mp["caption"]))

            # Parse any priced items already visible in default Menu view
            for it in _parse_gmaps_menu_text(menu_dom.get("text") or ""):
                k = f"{(it.category_name or '').lower()}::{it.name_original.lower()}"
                if k not in menu_items_by_key:
                    menu_items_by_key[k] = it

            # 2. Click through structured Menu category pills (e.g. Curry, Mains, Entree...) to get exact priced items!
            pills = (menu_dom.get("categoryPills") or [])[:24]
            for pill_name in pills:
                try:
                    btn = page.locator('div[role="main"] button').filter(has_text=re.compile(f"^{re.escape(pill_name)}$"))
                    if await btn.count() == 0:
                        continue
                    await btn.first.click(timeout=2000)
                    await page.wait_for_timeout(750)
                    # Scroll menu container to load all items in this category
                    for _ in range(2):
                        await page.evaluate(
                            """() => {
                                const sc = document.querySelector('div[role="main"] div.m6QErb.DxyBCb');
                                if (sc) sc.scrollBy(0, 1000);
                            }"""
                        )
                        await page.wait_for_timeout(300)
                    cat_text = await page.locator('div[role="main"]').inner_text()
                    parsed_cat = _parse_gmaps_menu_text(cat_text, forced_category=pill_name)
                    for it in parsed_cat:
                        k = f"{(it.category_name or '').lower()}::{it.name_original.lower()}"
                        if k not in menu_items_by_key:
                            menu_items_by_key[k] = it
                except Exception:
                    continue

            # 3. Merge Highlights dishes (attach Popular badge / dish photo to priced item, or add as Highlight item)
            name_lookup = {it.name_original.lower(): it for it in menu_items_by_key.values()}
            for hd in menu_dom.get("highlightDishes") or []:
                hname = hd["name"]
                hlow = hname.lower()
                if hlow in name_lookup:
                    existing_it = name_lookup[hlow]
                    if not existing_it.image_url and hd.get("img"):
                        existing_it.image_url = hd["img"]
                    if hd.get("popular") and existing_it.rating is None:
                        existing_it.rating = ScrapedItemRating(
                            popularity_badge="Popular on Google Maps",
                            raw_rating_text="Popular",
                        )
                else:
                    hi_item = ScrapedMenuItem(
                        name_original=hname,
                        category_name="Highlights",
                        base_price=None,
                        image_url=hd.get("img"),
                        rating=ScrapedItemRating(
                            popularity_badge="Popular on Google Maps",
                            raw_rating_text="Popular",
                        )
                        if hd.get("popular")
                        else None,
                    )
                    menu_items_by_key[f"highlights::{hlow}"] = hi_item
                    name_lookup[hlow] = hi_item

            menu_items = list(menu_items_by_key.values())
        except Exception:
            pass

    priced_count = sum(1 for it in menu_items if it.base_price is not None)

    # Fallback: if < 3 priced items and no Menu photos yet, check Photos -> Menu tab (aria-label="Menu")!
    if priced_count < 3 and len(menu_image_urls) == 0:
        try:
            ov_tab = page.locator('button[role="tab"]:has-text("Overview")')
            if await ov_tab.count() > 0:
                await ov_tab.first.click(timeout=2000)
                await page.wait_for_timeout(1000)
            see_photos = page.locator('button:has-text("See photos"), button[aria-label^="Photo of "]')
            if await see_photos.count() > 0:
                await see_photos.first.click(timeout=3000)
                await page.wait_for_timeout(2200)
                photo_menu_tab = page.locator('button[role="tab"][aria-label="Menu"], button[role="tab"]:has-text("Menu")')
                if await photo_menu_tab.count() > 0:
                    await photo_menu_tab.first.click(timeout=2500)
                    await page.wait_for_timeout(1800)
                    for _ in range(2):
                        await page.evaluate(
                            """() => {
                                const sc = document.querySelector('div.m6QErb.DxyBCb');
                                if (sc) sc.scrollBy(0, 900);
                            }"""
                        )
                        await page.wait_for_timeout(600)
                    urls = await page.evaluate(
                        """() => {
                            const out = [];
                            document.querySelectorAll('a[data-photo-index] div[style*="googleusercontent"], div[role="img"][style*="googleusercontent"], img[src*="googleusercontent"]').forEach(el => {
                                const s = el.getAttribute('style') || el.getAttribute('src') || '';
                                const m = s.match(/https:[^"')\\s]+googleusercontent[^"')\\s]+/);
                                if (m && !m[0].includes('=s32') && !m[0].includes('=s40') && !m[0].includes('/a/')) {
                                    out.push(m[0]);
                                }
                            });
                            return [...new Set(out)];
                        }"""
                    )
                    for u in urls[:max_menu_images]:
                        menu_image_urls.append((u, "Google Maps Photos > Menu"))
                back_btn = page.locator('button[aria-label="Back"]')
                if await back_btn.count() > 0:
                    await back_btn.first.click(timeout=2500)
                    await page.wait_for_timeout(1200)
        except Exception:
            pass

    # Download menu images to data/raw/google_maps/ when priced structured menu is absent/incomplete
    # (or save up to 4 menu photos even when digital menu exists so menu sheets are preserved!)
    img_cap = max_menu_images if priced_count < 3 else 4
    saved_menu_images: list[ScrapedMenuImage] = []
    seen_img_urls: set[str] = set()
    for idx, (img_url, caption) in enumerate(menu_image_urls):
        if len(saved_menu_images) >= img_cap:
            break
        if img_url in seen_img_urls:
            continue
        seen_img_urls.add(img_url)
        stored = download_menu_image(
            url=img_url,
            channel="GOOGLE_MAPS",
            branch_id=preview_branch_id,
            branch_name=name,
            image_category="MENU",
            caption=caption,
            sort_order=idx,
            cfg=cfg,
            client=http_client,
        )
        if stored:
            saved_menu_images.append(stored)

    # Extract Reviews (up to cfg.max_reviews_per_platform)
    reviews: list[ScrapedReview] = []
    rev_tab = page.locator('button[role="tab"]:has-text("Reviews")')
    if await rev_tab.count() > 0:
        try:
            await rev_tab.first.click(timeout=3000)
            await page.wait_for_timeout(2000)
            # Scroll until we have max_reviews unique reviews or hit scroll end
            stagnant = 0
            prev_r = 0
            for _ in range(15):
                cur_r = await page.evaluate(
                    "() => new Set([...document.querySelectorAll('div[data-review-id]')].map(e => e.getAttribute('data-review-id'))).size"
                )
                if cur_r >= cfg.max_reviews_per_platform:
                    break
                if cur_r == prev_r:
                    stagnant += 1
                else:
                    stagnant = 0
                    prev_r = cur_r
                if stagnant >= 3:
                    break
                await page.evaluate(
                    """() => {
                        const sc = document.querySelector('div.m6QErb.DxyBCb.kA9KIf.dS8AEf') || document.querySelector('div[role="main"] div.m6QErb.DxyBCb');
                        if (sc) sc.scrollTop = sc.scrollHeight;
                    }"""
                )
                await page.wait_for_timeout(900)

            # Expand truncated "More" buttons inside visible reviews
            try:
                await page.evaluate(
                    """() => {
                        document.querySelectorAll('div[data-review-id] button.w8nwRe').forEach(b => b.click());
                    }"""
                )
                await page.wait_for_timeout(600)
            except Exception:
                pass

            raw_revs = await page.evaluate(
                """(maxCount) => {
                    const seen = new Set();
                    const out = [];
                    const cards = document.querySelectorAll('div[data-review-id]');
                    for (const c of cards) {
                        const rid = c.getAttribute('data-review-id');
                        if (!rid || seen.has(rid)) continue;
                        // Ensure this element actually contains the review text/author block
                        const author = c.querySelector('div.d4r55')?.innerText?.trim() || null;
                        if (!author) continue;
                        seen.add(rid);
                        const profile = c.querySelector('button[data-href*="contrib"]')?.getAttribute('data-href') || null;
                        const starAria = c.querySelector('span[role="img"][aria-label*="star"]')?.getAttribute('aria-label') || null;
                        const relDate = c.querySelector('span.rsqaWe')?.innerText?.trim() || null;
                        const text = c.querySelector('span.wiI7pd')?.innerText?.trim() || null;
                        const ownerReply = c.querySelector('div.CDe7pd div.wiI7pd')?.innerText?.trim()
                            || c.querySelector('div.CDe7pd')?.innerText?.trim() || null;
                        const likesTxt = c.querySelector('span.pkWtMe')?.innerText?.trim() || null;
                        const extras = [...c.querySelectorAll('div.PBK6be')].map(e => e.innerText.replace(/\\s+/g, ' ').trim());
                        const photos = [];
                        c.querySelectorAll('button.Tya61d').forEach(b => {
                            const m = (b.getAttribute('style') || '').match(/url\\(["']?(https:[^"')]+)["']?\\)/);
                            if (m) photos.push(m[1]);
                        });
                        out.push({rid, author, profile, starAria, relDate, text, ownerReply, likesTxt, extras, photos});
                        if (out.length >= maxCount) break;
                    }
                    return out;
                }""",
                cfg.max_reviews_per_platform,
            )

            for r in raw_revs:
                star_val = None
                if r.get("starAria"):
                    m_st = re.search(r"(\d+(?:\.\d+)?)", r["starAria"])
                    if m_st:
                        star_val = Decimal(m_st.group(1)).quantize(Decimal("0.01"))
                mentioned_dishes: list[str] = []
                for ex in r.get("extras") or []:
                    if "recommended dishes" in ex.lower():
                        dish_part = re.sub(r"^recommended dishes:?\s*", "", ex, flags=re.I)
                        mentioned_dishes.extend([d.strip() for d in dish_part.split(",") if d.strip()])
                reviews.append(
                    ScrapedReview(
                        external_review_id=r["rid"],
                        author_name=r.get("author"),
                        author_profile_url=r.get("profile"),
                        rating_score=star_val,
                        review_text=r.get("text"),
                        published_relative=r.get("relDate"),
                        likes_count=parse_int_from_text(r.get("likesTxt")),
                        owner_reply_text=r.get("ownerReply"),
                        mentioned_dishes=mentioned_dishes,
                        photo_urls=r.get("photos") or [],
                    )
                )
        except Exception:
            pass

    # Store rating object
    store_rating = None
    if overview_data.get("ratingScore") or overview_data.get("ratingCount"):
        store_rating = ScrapedStoreRating(
            rating_score=Decimal(overview_data["ratingScore"]).quantize(Decimal("0.01"))
            if overview_data.get("ratingScore")
            else None,
            rating_count=parse_int_from_text(overview_data.get("ratingCount")),
            price_level=overview_data.get("priceLevel"),
        )

    # Menu status metadata
    if menu_items and saved_menu_images:
        menu_status = "STRUCTURED_AND_IMAGES"
    elif menu_items:
        menu_status = "STRUCTURED"
    elif saved_menu_images:
        menu_status = "IMAGES_ONLY"
    elif overview_data.get("limitedView"):
        menu_status = "LIMITED_VIEW_NO_MENU"
    else:
        menu_status = "NONE_FOUND"

    # Detect actual postcode from address (e.g. UNSW 2052 vs Kensington 2033)
    detected_pc = cfg.postcode
    if address_full:
        for pc in (*cfg.extra_postcodes, cfg.postcode):
            if re.search(rf"\b{re.escape(pc)}\b", address_full):
                detected_pc = pc
                break

    place = ScrapedPlace(
        platform="GOOGLE_MAPS",
        fulfillment_type="DINE_IN",
        external_id=pid,
        external_url=final_url.split("?")[0] + "?hl=en",
        name_original=name,
        address_full=address_full,
        area_id=cfg.area_id,
        suburb=cfg.suburb,
        state=cfg.state,
        postcode=detected_pc,
        country=cfg.country,
        latitude=Decimal(f"{lat:.7f}") if lat is not None else None,
        longitude=Decimal(f"{lng:.7f}") if lng is not None else None,
        primary_category=primary_category,
        categories=[primary_category] if primary_category else [],
        venue_type=decision.venue_type,
        cuisine_tags=list(decision.cuisine_tags),
        phone=overview_data.get("phone"),
        website_url=overview_data.get("websiteHref"),
        opening_hours=opening_hours or None,
        dine_in_status=dine_in_status,
        delivery_status=delivery_status,
        pickup_status=pickup_status,
        price_level=overview_data.get("priceLevel"),
        business_status=overview_data.get("businessStatus") or "OPERATIONAL",
        store_rating=store_rating,
        menu_items=menu_items,
        menu_images=saved_menu_images,
        reviews=reviews,
        delivery_links=overview_data.get("deliveryLinks") or {},
        observed_at=datetime.now(timezone.utc),
        parser_version="gmaps_playwright_v1",
        raw_metadata={
            "google_maps_limited_view": overview_data.get("limitedView", False),
            "menu_status": menu_status,
            "menu_external_url": overview_data.get("menuHref"),
            "review_dish_mentions": overview_data.get("dishChips") or [],
            "location_verification": loc_reason,
            "discovery_queries": candidate.get("queries") or [],
        },
    )
    return place, "ok"


async def scrape_all_kingsford_google_maps(
    cfg: ScraperConfig,
    headless: bool = True,
    user_data_dir: Path | None = None,
    limit: int | None = None,
    resume: bool = True,
    interactive_login_wait: bool = False,
) -> dict[str, Any]:
    """Scrape all discovered places in cfg.suburb with per-place JSON checkpointing."""
    out_dir = cfg.processed_data_root / cfg.gmaps_folder
    places_dir = out_dir / "places"
    places_dir.mkdir(parents=True, exist_ok=True)
    discovered_path = out_dir / "discovered_places.json"
    excluded_detail_path = out_dir / "excluded_at_detail.json"

    if not discovered_path.exists():
        await discover_kingsford_places(cfg, headless=headless, user_data_dir=user_data_dir)

    candidates = json.loads(discovered_path.read_text(encoding="utf-8"))
    if limit is not None:
        candidates = candidates[:limit]

    excluded_detail: list[dict[str, Any]] = []
    if excluded_detail_path.exists():
        try:
            excluded_detail = json.loads(excluded_detail_path.read_text(encoding="utf-8"))
        except Exception:
            excluded_detail = []
    excluded_ids = {e.get("external_id") for e in excluded_detail}

    stats = {
        "total_candidates": len(candidates),
        "scraped_ok": 0,
        "skipped_checkpoint": 0,
        "excluded": 0,
        "failed": 0,
        "blocked": False,
        "limited_view_detected": False,
    }

    async with async_playwright() as p:
        browser, context = await open_browser_context(p, headless=headless, user_data_dir=user_data_dir)
        page = await context.new_page()
        if interactive_login_wait and not headless:
            await page.goto("https://www.google.com/maps?hl=en", wait_until="domcontentloaded")
            print("\n>>> Please sign in to Google in the opened Chromium window to exit Limited View, then press Enter here...", flush=True)
            await asyncio.to_thread(input)

        http_client = httpx.Client(
            timeout=25.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        )
        try:
            for idx, cand in enumerate(candidates, 1):
                ext_id = cand["external_id"]
                safe_fname = f"{slugify(cand.get('name') or 'place', 40)}_{hashlib.sha256(ext_id.encode()).hexdigest()[:12]}.json"
                target_file = places_dir / safe_fname

                if resume and (target_file.exists() or ext_id in excluded_ids):
                    stats["skipped_checkpoint"] += 1
                    continue

                print(f"[GMaps {idx}/{len(candidates)}] Scraping: {cand.get('name')}", flush=True)
                try:
                    place, reason = await scrape_google_maps_place(page, cand, cfg, http_client)
                    if place is None:
                        stats["excluded"] += 1
                        excluded_detail.append({**cand, "exclusion_reason": reason})
                        excluded_ids.add(ext_id)
                        excluded_detail_path.write_text(
                            json.dumps(excluded_detail, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                        print(f"  -> excluded ({reason})", flush=True)
                    else:
                        if place.raw_metadata.get("google_maps_limited_view"):
                            stats["limited_view_detected"] = True
                        target_file.write_text(place.model_dump_json(indent=2), encoding="utf-8")
                        stats["scraped_ok"] += 1
                        print(
                            f"  -> OK | rating={place.store_rating.rating_score if place.store_rating else None} "
                            f"({place.store_rating.rating_count if place.store_rating else 0}) | "
                            f"items={len(place.menu_items)} | imgs={len(place.menu_images)} | reviews={len(place.reviews)} | "
                            f"menu_status={place.raw_metadata.get('menu_status')}",
                            flush=True,
                        )
                except AntiBotBlockedError as blk:
                    stats["blocked"] = True
                    stats["block_error"] = str(blk)
                    print(f"  !! BLOCKED: {blk}. Stopping cleanly without bypassing.", flush=True)
                    break
                except Exception as exc:
                    stats["failed"] += 1
                    print(f"  !! Error on {cand.get('name')}: {exc}", flush=True)

                await polite_delay(cfg.min_delay_seconds, cfg.max_delay_seconds)
        finally:
            http_client.close()
            await context.close()
            if browser is not None:
                await browser.close()

    return stats

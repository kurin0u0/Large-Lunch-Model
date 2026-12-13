"""Phase 0: Data Foundation Fixes (P0-1 through P0-6) per Opus design review §4.1.

- P0-1: Measure and report V3 -> V1 canonical mapping completeness (dishes & prices).
- P0-2: Migrate order-level delivery fees out of dish price rows into `channel_fee_observation`.
- P0-3: Tag conditional prices (`MEMBER_ONLY` / `GUEST` / `PROMO` / `STANDARD`) and flag
        superseded `REGULAR + UNPRICED` placeholder rows when priced variants exist on the same dish+channel.
- P0-4: Populate exact integer `base_price_cents` alongside `base_price` to eliminate SQLite string-compare bugs.
- P0-5: Set honest freshness semantics on OCR photo prices (`evidence_age='UNKNOWN'`, `freshness_state='UNKNOWN'`).
- P0-6: Split `dishes.dietary_tags_json` cleanly into `menu_label_raw_json` (removing flavor `spicy` and allergen hints
        from the dietary cert array so Tier 1 ingests them into their proper typed evidence keys).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import sqlite3
import uuid

PHASE0_UUID_NS = uuid.UUID("c3178fa4-99b2-4e11-84c6-f5e2c912d0a1")

ALLOWED_PRICE_CONDITIONS = frozenset({"UNKNOWN", "STANDARD", "GUEST", "TIME_WINDOW", "MEMBER_ONLY", "PROMO"})
STANDARD_ELIGIBLE_CHANNELS = frozenset({"UBER_EATS", "GOOGLE_MAPS"})
RESTRICTED_CONDITIONS = frozenset({"MEMBER_ONLY", "GUEST", "TIME_WINDOW", "PROMO"})

MEMBER_RE = re.compile(r"\b(member|members|club[- ]?member|members?[- ]?only|member[- ]?price|vip)\b|会员|會員", re.IGNORECASE)
MEMBER_DISH_RE = re.compile(r"\b(members?[- ]?only|member[- ]?price|club[- ]?member)\b|会员价|會員價", re.IGNORECASE)
GUEST_RE = re.compile(r"\b(guest|guests|visitor|visitors|non[- ]?member)\b|非会员|非會員", re.IGNORECASE)
TIME_WINDOW_RE = re.compile(
    r"(?:\b(?:before|after)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\b(?:lunch|dinner|breakfast)\s+only\b|下午四[点點]之?[前后後]|午市限定|晚市限定)",
    re.IGNORECASE,
)
PROMO_RE = re.compile(
    r"\b(wednesday\s+night|tuesday\s+special|happy\s+hour|lunch\s+special\s+only|promo|promotion|student\s+discount)\b|特价|特價|优惠|優惠",
    re.IGNORECASE,
)
AMBIGUOUS_CONDITION_RE = re.compile(
    r"\b(senior|seniors|concession|staff\s+price|cardholder|club\s+price|with\s+purchase|min(?:imum)?\s+spend|t\s*&\s*c)\b|仅限|僅限",
    re.IGNORECASE,
)

# Tags that belong purely in raw menu labels (dietary certs) vs spice/allergens split out in P0-6
PURE_DIETARY_CERT_LABELS = {
    "vegetarian",
    "vegan",
    "halal",
    "gluten_free",
    "gluten_free_option",
    "vegan_option",
    "vegetarian_option",
    "dairy_free",
    "nut_free",
}


def stable_p0_id(kind: str, *parts: str) -> str:
    return str(uuid.uuid5(PHASE0_UUID_NS, "|".join([kind, *(p.strip().lower() for p in parts)])))


def to_cents(price_str: str | None) -> int | None:
    if price_str is None:
        return None
    s = str(price_str).strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if d < 0:
        return None
    return int((d * 100).to_integral_value())


def classify_price_condition(
    variant_key: str | None,
    variant_label: str | None,
    dish_name: str | None,
    *,
    price_status: str | None = None,
    source_channel: str | None = None,
    price_raw_text: str | None = None,
    dish_description: str | None = None,
    existing_condition: str | None = None,
) -> str:
    """Classify `price_condition` monotonically safely (P0-D).

    Precedence & safety invariants:
    1. Non-`VALID` prices or non-whitelisted `source_channel` always return `'UNKNOWN'`.
    2. Upstream exclusionary conditions (`MEMBER_ONLY`, `PROMO`) are NEVER weakened into
       `GUEST`, `TIME_WINDOW`, or `STANDARD` by weaker text cues.
    3. Explicit `UNKNOWN` (`existing_condition == 'UNKNOWN'`) is sticky and NEVER silently
       promoted to `STANDARD`; only unclassified rows (`existing_condition is None`) or
       existing `STANDARD` rows on verified channels without any conditional/ambiguous cues
       resolve to `STANDARD`.
    """
    if price_status != "VALID" or source_channel not in STANDARD_ELIGIBLE_CHANNELS:
        return "UNKNOWN"

    vkey_spaced = (variant_key or "").replace("_", " ")
    var_text = f"{vkey_spaced} {variant_label or ''}"
    raw_text = price_raw_text or ""
    dish_text = dish_name or ""
    desc_text = dish_description or ""
    all_text = f"{var_text} {dish_text} {desc_text} {raw_text}"

    # Strongest exclusions first: upstream or text MEMBER_ONLY cannot be weakened to GUEST/TIME_WINDOW.
    if (
        existing_condition == "MEMBER_ONLY"
        or MEMBER_RE.search(var_text)
        or MEMBER_RE.search(raw_text)
        or MEMBER_DISH_RE.search(dish_text)
        or MEMBER_DISH_RE.search(desc_text)
    ):
        return "MEMBER_ONLY"

    # Upstream PROMO is never weakened into a budget-eligible TIME_WINDOW or GUEST price.
    if existing_condition == "PROMO":
        return "PROMO"

    # Ambiguous conditional cues stay UNKNOWN rather than entering standard budget.
    if AMBIGUOUS_CONDITION_RE.search(all_text):
        return "UNKNOWN"

    if GUEST_RE.search(var_text) or GUEST_RE.search(raw_text):
        return "GUEST"
    if TIME_WINDOW_RE.search(all_text):
        return "TIME_WINDOW"
    if PROMO_RE.search(all_text):
        return "PROMO"
    if existing_condition in RESTRICTED_CONDITIONS:
        return existing_condition
    if existing_condition == "UNKNOWN":
        # Sticky UNKNOWN: never auto-promote an upstream or default UNKNOWN row to STANDARD!
        return "UNKNOWN"
    return "STANDARD"


def run_phase0(conn: sqlite3.Connection) -> dict:
    """Execute Phase 0 cleanup idempotently inside a transaction and return audit metrics."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    metrics: dict[str, int | float] = {}

    # P0-1: Canonical mapping completeness audit
    d_tot = cur.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    d_mapped = cur.execute("SELECT COUNT(*) FROM dishes WHERE canonical_menu_item_id IS NOT NULL").fetchone()[0]
    p_tot = cur.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
    p_mapped = cur.execute("SELECT COUNT(*) FROM prices WHERE canonical_offer_version_id IS NOT NULL").fetchone()[0]
    metrics["p0_1_dishes_total"] = d_tot
    metrics["p0_1_dishes_canonical_mapped"] = d_mapped
    metrics["p0_1_dishes_canonical_pct"] = round(d_mapped / d_tot * 100, 2) if d_tot else 0.0
    metrics["p0_1_prices_total"] = p_tot
    metrics["p0_1_prices_canonical_mapped"] = p_mapped
    metrics["p0_1_prices_canonical_pct"] = round(p_mapped / p_tot * 100, 2) if p_tot else 0.0

    with conn:
        # P0-2: Populate channel_fee_observation from store-level Uber Eats observations
        cur.execute("DELETE FROM channel_fee_observation")
        fee_rows = cur.execute(
            """
            SELECT r.restaurant_id, r.area_id, r.suburb, r.ubereats_delivery_fee_text,
                   p.delivery_fee, MAX(p.observed_at) AS observed_at
            FROM restaurants r
            JOIN prices p ON p.restaurant_id = r.restaurant_id
            WHERE p.source_channel = 'UBER_EATS'
            GROUP BY r.restaurant_id, r.area_id, r.suburb, r.ubereats_delivery_fee_text, p.delivery_fee
            """
        ).fetchall()

        fee_inserted = 0
        for r in fee_rows:
            obs_at = r["observed_at"] or now_iso
            fid = stable_p0_id("fee_obs", r["restaurant_id"], "UBER_EATS", "DELIVERY_FEE", obs_at[:10])
            ctx = json.dumps(
                {
                    "area_id": r["area_id"],
                    "suburb": r["suburb"],
                    "scope": "STORE_LEVEL_SCRAPE_OBSERVATION",
                    "note": "Order-level excluded fee; never add to MENU_SUBTOTAL",
                },
                ensure_ascii=False,
            )
            cur.execute(
                """
                INSERT OR REPLACE INTO channel_fee_observation (
                    fee_observation_id, restaurant_id, source_channel, fee_type,
                    amount, raw_text, context_json, observed_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fid,
                    r["restaurant_id"],
                    "UBER_EATS",
                    "DELIVERY_FEE",
                    r["delivery_fee"],
                    r["ubereats_delivery_fee_text"],
                    ctx,
                    obs_at,
                    now_iso,
                ),
            )
            fee_inserted += 1
        metrics["p0_2_channel_fee_observations"] = fee_inserted

        # P0-3, P0-4, P0-5: Update prices with price_condition, base_price_cents, evidence_age, freshness_state
        price_rows = cur.execute(
            """
            SELECT p.price_id, p.dish_id, p.source_channel, p.variant_key, p.variant_label,
                   p.base_price, p.price_raw_text, p.price_status, p.price_condition,
                   p.extraction_method, d.name_original AS dish_name, d.description AS dish_description
            FROM prices p
            JOIN dishes d ON d.dish_id = p.dish_id
            """
        ).fetchall()

        cond_counts = {
            "STANDARD": 0,
            "MEMBER_ONLY": 0,
            "GUEST": 0,
            "TIME_WINDOW": 0,
            "PROMO": 0,
            "UNKNOWN": 0,
        }
        cents_set = 0
        photo_unknown_freshness = 0

        updates = []
        for pr in price_rows:
            cond = classify_price_condition(
                pr["variant_key"],
                pr["variant_label"],
                pr["dish_name"],
                price_status=pr["price_status"],
                source_channel=pr["source_channel"],
                price_raw_text=pr["price_raw_text"],
                dish_description=pr["dish_description"],
                existing_condition=pr["price_condition"],
            )
            cond_counts[cond] += 1
            cents = to_cents(pr["base_price"])
            if cents is not None:
                cents_set += 1

            # P0-5: OCR photo prices have unknown capture date -> evidence_age='UNKNOWN', freshness_state='UNKNOWN'
            if pr["source_channel"] == "GOOGLE_MAPS" and pr["extraction_method"] in ("CV_VLM_OCR", "CV_DISH_VISION"):
                ev_age = "UNKNOWN"
                fresh = "UNKNOWN"
                photo_unknown_freshness += 1
            elif pr["source_channel"] == "UBER_EATS":
                ev_age = "OBSERVED_LIVE"
                fresh = "FRESH"
            else:
                ev_age = "UNKNOWN"
                fresh = "UNKNOWN"

            updates.append((cond, ev_age, fresh, cents, pr["price_id"]))

        cur.executemany(
            """
            UPDATE prices
            SET price_condition = ?, evidence_age = ?, freshness_state = ?, base_price_cents = ?, is_placeholder = 0
            WHERE price_id = ?
            """,
            updates,
        )

        # P0-3b: Flag superseded REGULAR + UNPRICED placeholders when same (dish_id, source_channel) has VALID priced rows
        cur.execute(
            """
            UPDATE prices
            SET is_placeholder = 1
            WHERE variant_key = 'REGULAR'
              AND price_status = 'UNPRICED'
              AND EXISTS (
                  SELECT 1 FROM prices p2
                  WHERE p2.dish_id = prices.dish_id
                    AND p2.source_channel = prices.source_channel
                    AND p2.price_status = 'VALID'
              )
            """
        )
        placeholders_flagged = cur.execute("SELECT COUNT(*) FROM prices WHERE is_placeholder = 1").fetchone()[0]

        metrics["p0_3_member_only_prices"] = cond_counts["MEMBER_ONLY"]
        metrics["p0_3_guest_prices"] = cond_counts["GUEST"]
        metrics["p0_3_time_window_prices"] = cond_counts["TIME_WINDOW"]
        metrics["p0_3_promo_prices"] = cond_counts["PROMO"]
        metrics["p0_3_unknown_prices"] = cond_counts["UNKNOWN"]
        metrics["p0_3_standard_prices"] = cond_counts["STANDARD"]
        metrics["p0_3_placeholders_flagged"] = placeholders_flagged
        metrics["p0_4_prices_with_cents"] = cents_set
        metrics["p0_5_photo_prices_marked_unknown_freshness"] = photo_unknown_freshness

        # P0-6: Split dishes.dietary_tags_json -> preserve raw in menu_label_raw_json; clean dietary_tags_json to pure dietary certs
        dishes_with_tags = cur.execute(
            "SELECT dish_id, dietary_tags_json, menu_label_raw_json FROM dishes WHERE dietary_tags_json IS NOT NULL OR menu_label_raw_json IS NOT NULL"
        ).fetchall()
        split_dishes = 0
        spicy_moved = 0
        allergen_moved = 0
        for dr in dishes_with_tags:
            # Idempotent: prefer menu_label_raw_json if already populated on re-run
            raw_json_str = dr["menu_label_raw_json"] or dr["dietary_tags_json"]
            if not raw_json_str:
                continue
            try:
                raw_tags = json.loads(raw_json_str)
            except Exception:
                continue
            if not isinstance(raw_tags, list):
                continue
            norm_raw = [str(t).strip().lower() for t in raw_tags if str(t).strip()]
            pure_certs = []
            for t in norm_raw:
                if t == "spicy":
                    spicy_moved += 1
                elif t.startswith("contains_"):
                    allergen_moved += 1
                elif t in PURE_DIETARY_CERT_LABELS:
                    pure_certs.append(t)
            split_dishes += 1
            cur.execute(
                "UPDATE dishes SET menu_label_raw_json = ?, dietary_tags_json = ? WHERE dish_id = ?",
                (
                    json.dumps(norm_raw, ensure_ascii=False) if norm_raw else None,
                    json.dumps(pure_certs, ensure_ascii=False) if pure_certs else None,
                    dr["dish_id"],
                ),
            )
        metrics["p0_6_dishes_raw_labels_preserved"] = split_dishes
        metrics["p0_6_spicy_tags_split_out"] = spicy_moved
        metrics["p0_6_allergen_tags_split_out"] = allergen_moved

    return metrics

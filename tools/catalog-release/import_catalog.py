"""Read a V4/V5 annotated SQLite snapshot without modifying it. Only --stage sends records to an authorized Java API."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services.enrichment.tier1 import parse_day_intervals  # noqa: E402

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FISH_MASK = re.compile(
    r"\b(?:avocado|inari|kappa|cucumber)\s+nigiri\b|鱼香|魚香|\byu\s*xiang\b|"
    r"\bfish[- ]?flavou?r(?:ed)?\b|\bfish[-\s]+fragrant\b|\bfish[- ]?free\b|\bno\s+fish\b|"
    r"\b(?:vegan|vegetarian)\s+fish\b",
    re.I,
)
FISH = re.compile(r"sashimi|chirashi|nigiri|salmon|\btuna\b|\bfish\b|刺身|三文鱼|三文魚|金枪鱼|金槍魚|鳗鱼|鰻魚", re.I)
POSITIVE = {"CONFIRMED_PRESENT", "LIKELY_PRESENT"}
DB_CONDITIONS = {"UNKNOWN", "STANDARD", "GUEST", "TIME_WINDOW", "MEMBER_ONLY", "PROMO"}
EXACT_WINDOW_RE = re.compile(r"^(BEFORE_4PM|AFTER_4PM)(?:_.*)?$", re.I)
CONFLICT_MEMBER_PROMO_RE = re.compile(
    r"\b(?:member|members|vip|promo|promotion|happy\s+hour|student\s+discount)\b|会员|會員|特价|特價|优惠|優惠",
    re.I,
)
TIME_WINDOW_HINT_RE = re.compile(r"\b(?:before|after)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|下午四[点點]", re.I)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def windows(raw):
    hours = json.loads(raw or "null")
    if not hours:
        return None
    out = []
    for day, name in enumerate(DAYS, 1):
        ranges = parse_day_intervals(hours.get(name, ""))
        if ranges is None:
            return None
        for start, end in ranges:
            out.append(dict(day=day, start=start, end=min(1440, end)))
            if end > 1440:
                out.append(dict(day=day % 7 + 1, start=0, end=end - 1440))
    return out


def money(raw):
    if raw is None:
        return None
    value = Decimal(str(raw))
    check(value.is_finite() and value >= 0 and value == value.quantize(Decimal(".01")), "Invalid AUD amount")
    return format(value, ".2f")


def timestamp(raw):
    check(datetime.fromisoformat(raw.replace("Z", "+00:00")).tzinfo is not None, "Missing timezone")
    return raw


def restaurants(conn):
    fees = {f["restaurant_id"]: f for f in conn.execute("""
        SELECT restaurant_id,amount,observed_at FROM channel_fee_observation
        WHERE source_channel='UBER_EATS' AND fee_type='DELIVERY_FEE' ORDER BY observed_at
    """)}
    for row in conn.execute("""
        SELECT r.restaurant_id,r.name_original,r.name_zh,r.name_en,r.area_id,r.address_full,r.latitude,r.longitude,
               r.google_maps_url,r.ubereats_url,r.dine_in_status,r.delivery_status,r.observed_at,
               r.gmaps_rating,r.opening_hours_json,p.venue_type_normalized,p.cuisine_group,p.sub_cuisine,
               p.serves_lunch,p.typical_main_price_dinein,p.typical_main_price_delivery,p.budget_tier
        FROM restaurants r JOIN restaurant_profile p USING(restaurant_id) ORDER BY r.restaurant_id
    """):
        fee = fees.get(row["restaurant_id"])
        delivery_link = row["ubereats_url"]
        maps = row["google_maps_url"]
        check(not maps or maps.startswith("https://www.google.com/maps/"), "Invalid Google Maps destination")
        check(not delivery_link or delivery_link.startswith("https://www.ubereats.com/au/store/"), "Invalid delivery destination")
        yield dict(
            restaurantId=row["restaurant_id"], name=row["name_original"], nameZh=row["name_zh"], nameEn=row["name_en"],
            area=row["area_id"], address=row["address_full"], latitude=row["latitude"], longitude=row["longitude"],
            venueType=row["venue_type_normalized"], cuisine=row["cuisine_group"], subCuisine=row["sub_cuisine"],
            servesLunch=bool(row["serves_lunch"]) if row["serves_lunch"] is not None else None,
            budgetTier=row["budget_tier"], rating=row["gmaps_rating"], mapsUrl=maps, deliveryUrl=delivery_link,
            dineIn=row["dine_in_status"] == "SUPPORTED" and bool(maps),
            delivery=row["delivery_status"] == "SUPPORTED" and bool(delivery_link),
            observedAt=timestamp(row["observed_at"]), windows=windows(row["opening_hours_json"]),
            dineInMedian=money(row["typical_main_price_dinein"]), deliveryMedian=money(row["typical_main_price_delivery"]),
            deliveryFee=money(fee["amount"]) if fee else None, feeObservedAt=timestamp(fee["observed_at"]) if fee else None,
        )


def guard(facets, name, *other_labels):
    """Guard imported auto-facets. Apply masks per field so one label cannot negate another."""
    if facets["allergen_fish"] not in POSITIVE and any(
        FISH.search(FISH_MASK.sub(" ", label or "")) for label in (name, *other_labels)
    ):
        facets["allergen_fish"] = "LIKELY_PRESENT"
    marine = ("allergen_fish", "allergen_crustacea", "allergen_mollusc")
    if facets["protein_seafood"] in {"PRESENT", "LIKELY_PRESENT"} and not any(facets[k] in POSITIVE for k in marine):
        for key in marine:
            if facets[key] == "UNKNOWN":
                facets[key] = "LIKELY_PRESENT"


def normalize_condition(raw_condition, variant_key, price_status, variant_label=None):
    """Map DB price_condition to release offer condition without ever implicitly defaulting to STANDARD."""
    if raw_condition is None or not str(raw_condition).strip():
        return "UNKNOWN"
    condition = str(raw_condition).strip().upper()
    check(condition in DB_CONDITIONS, f"Unsupported price_condition: {raw_condition}")
    if price_status != "VALID":
        return "UNKNOWN"

    vkey_raw = (variant_key or "").strip()
    vkey_spaced = vkey_raw.replace("_", " ")
    label_text = f"{vkey_spaced} {variant_label or ''}"

    # Legacy uncleaned snapshots: refuse to emit STANDARD when variant clearly signals member/promo/time-window.
    if condition == "STANDARD":
        if CONFLICT_MEMBER_PROMO_RE.search(label_text) or TIME_WINDOW_HINT_RE.search(label_text):
            return "UNKNOWN"
        return "STANDARD"

    # Never weaken PROMO or MEMBER_ONLY into a budget-eligible window.
    if condition in ("MEMBER_ONLY", "PROMO"):
        return condition

    if condition == "TIME_WINDOW":
        if CONFLICT_MEMBER_PROMO_RE.search(label_text):
            return "UNKNOWN"
        m = EXACT_WINDOW_RE.match(vkey_raw)
        if m:
            return m.group(1).upper()
        # Unwindowed or ambiguous time-restricted prices cannot enter budget safely.
        return "UNKNOWN"

    return condition


def offers(conn):
    for row in conn.execute("""
        SELECT p.price_id,p.restaurant_id,p.dish_id,p.source_channel,p.fulfillment_type,p.variant_key,p.variant_label,
               p.base_price,p.base_price_cents,p.tax_status,p.budget_scope,p.currency,p.price_status,
               p.price_condition,p.evidence_type,p.observed_at,d.name_original,d.name_zh,d.name_en,
               d.description,d.dish_type,f.*
        FROM prices p JOIN dishes d ON p.dish_id=d.dish_id AND p.restaurant_id=d.restaurant_id
        JOIN dish_filter_facets f ON f.dish_id=p.dish_id AND f.variant_key=p.variant_key AND f.restaurant_id=p.restaurant_id
        WHERE p.is_placeholder=0 ORDER BY p.price_id
    """):
        check((row["source_channel"], row["fulfillment_type"]) in
              {("GOOGLE_MAPS", "DINE_IN"), ("UBER_EATS", "DELIVERY")}, "Unexpected source or fulfillment")
        check(row["budget_scope"] == "MENU_SUBTOTAL" and row["currency"] == "AUD", "Unexpected currency or budget scope")
        cents = None
        if row["price_status"] == "VALID":
            cents = row["base_price_cents"]
            check(row["tax_status"] == "INCLUSIVE" and cents and cents > 0, "Invalid all-inclusive price")
            check(Decimal(money(row["base_price"])) * 100 == cents, "Price and cents mirror disagree")
        facets = {k: row[k] for k in row.keys() if k.startswith(("allergen_", "protein_", "cert_"))}
        guard(facets, row["name_original"], row["name_zh"], row["name_en"], row["variant_key"], row["variant_label"])
        condition = normalize_condition(
            row["price_condition"],
            row["variant_key"],
            row["price_status"],
            row["variant_label"],
        )
        yield dict(
            priceId=row["price_id"], restaurantId=row["restaurant_id"], dishId=row["dish_id"],
            dishName=row["name_original"], nameZh=row["name_zh"], nameEn=row["name_en"],
            description=row["description"], dishType=row["dish_type"], variantKey=row["variant_key"],
            variantLabel=row["variant_label"], channel=row["source_channel"], priceCents=cents,
            priceStatus=row["price_status"], condition=condition, evidence=row["evidence_type"],
            observedAt=timestamp(row["observed_at"]), facets=facets, spiceLevel=row["spice_level"],
            portion=row["portion_class"], conflict=bool(row["has_conflict"]), wilsonScore=row["wilson_score"],
        )


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")


def digest(body):
    return hashlib.sha256(body).hexdigest()


def build(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA query_only = ON")
        db.execute("BEGIN")
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity check failed")
        check(not db.execute("PRAGMA foreign_key_check").fetchone(), "Broken foreign keys")
        run = db.execute("SELECT mining_run_id,rules_version,input_snapshot_hash FROM mining_run ORDER BY created_at DESC LIMIT 1").fetchone()
        check(run and not db.execute("""
            SELECT 1 FROM item_attribute_evidence WHERE evidence_type='LLM_INFERRED'
              OR (attr_key LIKE 'allergen_%' AND attr_value='CONFIRMED_ABSENT' AND evidence_type NOT IN ('MENU_LABEL','HUMAN'))
              OR (attr_key LIKE 'cert_%' AND attr_value='CONFIRMED_PRESENT' AND evidence_type NOT IN ('MENU_LABEL','HUMAN'))
              LIMIT 1
        """).fetchone(), "Missing mining run or unsupported evidence")
        for proj in ("dish_filter_facets", "restaurant_profile", "restaurant_review_features"):
            mismatched = db.execute(
                f'SELECT 1 FROM "{proj}" WHERE mining_run_id != ? LIMIT 1',
                (run["mining_run_id"],),
            ).fetchone()
            check(not mismatched, f"Mixed-batch projection detected in {proj}")
        chunks = []
        counts = {}
        for kind, rows, count_query in [
            ("restaurants", restaurants(db), "SELECT COUNT(*) FROM restaurants"),
            ("offers", offers(db), "SELECT COUNT(*) FROM prices WHERE is_placeholder=0"),
        ]:
            count = 0
            group = []
            for row in rows:
                group.append(row)
                count += 1
                if len(group) == 80:
                    chunks.append(encode({"index": len(chunks), "restaurants": [], "offers": [], kind: group}))
                    group = []
            if group:
                chunks.append(encode({"index": len(chunks), "restaurants": [], "offers": [], kind: group}))
            check(count and count == db.execute(count_query).fetchone()[0], "Incomplete projection for " + kind)
            counts[kind] = count
    finally:
        db.close()
    check(max(map(len, chunks)) <= 512 * 1024, "Oversize chunk")
    manifest = digest("".join(map(digest, chunks)).encode("ascii"))
    metadata = dict(releaseId=manifest, snapshotHash=run["input_snapshot_hash"], rulesVersion=run["rules_version"],
                    expectedRestaurants=counts["restaurants"], expectedOffers=counts["offers"])
    return metadata, chunks


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def stage(origin, metadata, chunks):
    url = urlsplit(origin)
    check(url.hostname and not url.username and not url.password and not url.query and not url.fragment
          and url.path in ("", "/") and (url.scheme == "https" or
          (url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"})), "Use HTTPS or loopback HTTP")
    token = os.environ.get("CATALOG_TOKEN")
    check(token, "Set CATALOG_TOKEN to a short-lived operator access token")
    opener = build_opener(NoRedirects())
    base = origin.rstrip("/") + "/api/v1/admin/ingestion/batches"

    def post(suffix, payload):
        request = Request(base + suffix, data=payload, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with opener.open(request, timeout=20) as response:
            return json.load(response)["data"]

    release = "/" + metadata["releaseId"]
    post("", encode(metadata))
    for chunk in chunks:
        check(post(release + "/records", chunk) == digest(chunk), "Server chunk checksum mismatch")
    result = post(release + "/complete", encode({"manifestHash": metadata["releaseId"]}))
    print("Server release state:", result["status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=ROOT / "data/annotated/large_lunch_annotated.sqlite")
    parser.add_argument("--stage", metavar="API_ORIGIN", help="Explicitly upload a draft. Does not grant rights, review or publish.")
    args = parser.parse_args()
    metadata, chunks = build(args.sqlite)
    print(json.dumps(metadata))
    if args.stage:
        stage(args.stage, metadata, chunks)


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        sys.exit(f"Import failed (HTTP {exc.code})")
    except (ValueError, sqlite3.Error, OSError) as exc:
        sys.exit(str(exc))

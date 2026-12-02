from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import html
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator
import uuid

from .config import MIGRATIONS_DIR, REPO_ROOT, SOURCE_DEFINITIONS
from .models import ScrapedPlace

DEFAULT_SQLITE_PATH = REPO_ROOT / "data" / "exports" / "large_lunch_local.sqlite"
DEFAULT_MYSQL_EXPORT_PATH = REPO_ROOT / "data" / "exports" / "large_lunch_local_mysql.sql"

SQLITE_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS catalog_state (
    state_id INTEGER NOT NULL PRIMARY KEY,
    catalog_revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source (
    source_id TEXT NOT NULL PRIMARY KEY,
    source_type TEXT NOT NULL,
    provider TEXT NOT NULL,
    terms_url TEXT NULL,
    terms_checked_at TEXT NULL,
    permission_evidence_ref TEXT NULL,
    fetch_allowed TEXT NOT NULL DEFAULT 'UNKNOWN',
    storage_allowed TEXT NOT NULL DEFAULT 'UNKNOWN',
    display_allowed TEXT NOT NULL DEFAULT 'UNKNOWN',
    llm_processing_allowed TEXT NOT NULL DEFAULT 'UNKNOWN',
    retention_policy TEXT NULL,
    expires_at TEXT NULL,
    attribution_rules TEXT NULL,
    redistribution_allowed INTEGER NOT NULL DEFAULT 0,
    allowed_fields_json TEXT NULL,
    redacted_fields_json TEXT NULL,
    refresh_policy TEXT NULL,
    owner TEXT NOT NULL DEFAULT 'local-operator',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_record (
    source_record_id TEXT NOT NULL PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    external_id TEXT NULL,
    source_url TEXT NULL,
    observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    object_key TEXT NULL,
    local_rel_path TEXT NULL,
    parser_version TEXT NOT NULL DEFAULT 'v1',
    metadata_json TEXT NULL,
    delete_after TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS restaurant (
    restaurant_id TEXT NOT NULL PRIMARY KEY,
    name_original TEXT NOT NULL,
    name_en TEXT NULL,
    aliases_json TEXT NULL,
    description TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branch (
    branch_id TEXT NOT NULL PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurant(restaurant_id),
    name_original TEXT NOT NULL,
    name_en TEXT NULL,
    aliases_json TEXT NULL,
    area_id TEXT NOT NULL DEFAULT 'sydney_kingsford',
    suburb TEXT NOT NULL DEFAULT 'Kingsford',
    state TEXT NOT NULL DEFAULT 'NSW',
    postcode TEXT NOT NULL DEFAULT '2032',
    country TEXT NOT NULL DEFAULT 'Australia',
    address_full TEXT NULL,
    timezone TEXT NOT NULL DEFAULT 'Australia/Sydney',
    latitude TEXT NULL,
    longitude TEXT NULL,
    coord_source TEXT NULL,
    venue_type TEXT NOT NULL DEFAULT 'restaurant',
    cuisine_tags_json TEXT NULL,
    phone TEXT NULL,
    website_url TEXT NULL,
    google_maps_url TEXT NULL,
    opening_hours_json TEXT NULL,
    dine_in_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    delivery_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    pickup_status TEXT NOT NULL DEFAULT 'UNKNOWN',
    price_level TEXT NULL,
    business_status TEXT NOT NULL DEFAULT 'OPERATIONAL',
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    freshness_state TEXT NOT NULL DEFAULT 'FRESH',
    observed_at TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dish (
    dish_id TEXT NOT NULL PRIMARY KEY,
    name_original TEXT NOT NULL,
    name_en TEXT NULL,
    category TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS menu_item (
    menu_item_id TEXT NOT NULL PRIMARY KEY,
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    dish_id TEXT NULL REFERENCES dish(dish_id),
    name_original TEXT NOT NULL,
    name_en TEXT NULL,
    aliases_json TEXT NULL,
    category_name TEXT NULL,
    normalized_key TEXT NOT NULL,
    current_revision_id TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (branch_id, normalized_key)
);

CREATE TABLE IF NOT EXISTS menu_item_revision (
    menu_item_revision_id TEXT NOT NULL PRIMARY KEY,
    menu_item_id TEXT NOT NULL REFERENCES menu_item(menu_item_id),
    revision_no INTEGER NOT NULL DEFAULT 1,
    name_original TEXT NOT NULL,
    name_en TEXT NULL,
    category_name TEXT NULL,
    description TEXT NULL,
    dietary_facts_json TEXT NULL,
    allergen_facts_json TEXT NULL,
    image_url TEXT NULL,
    local_image_path TEXT NULL,
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    content_sha256 TEXT NOT NULL,
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (menu_item_id, revision_no)
);

CREATE TABLE IF NOT EXISTS offer (
    offer_id TEXT NOT NULL PRIMARY KEY,
    menu_item_id TEXT NOT NULL REFERENCES menu_item(menu_item_id),
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    fulfillment_type TEXT NOT NULL,
    variant_key TEXT NOT NULL DEFAULT 'REGULAR',
    variant_label TEXT NULL,
    external_item_id TEXT NULL,
    current_offer_version_id TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (menu_item_id, channel, fulfillment_type, variant_key)
);

CREATE TABLE IF NOT EXISTS offer_version (
    offer_version_id TEXT NOT NULL PRIMARY KEY,
    offer_id TEXT NOT NULL REFERENCES offer(offer_id),
    version_no INTEGER NOT NULL DEFAULT 1,
    base_price TEXT NULL,
    currency TEXT NOT NULL DEFAULT 'AUD',
    tax_status TEXT NOT NULL DEFAULT 'INCLUSIVE',
    budget_scope TEXT NOT NULL DEFAULT 'MENU_SUBTOTAL',
    option_groups_json TEXT NULL,
    availability TEXT NOT NULL DEFAULT 'AVAILABLE',
    availability_evidence_type TEXT NOT NULL DEFAULT 'LISTED_ON_MENU',
    delivery_fee TEXT NULL,
    service_fee TEXT NULL,
    excluded_fees_json TEXT NULL,
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    freshness_state TEXT NOT NULL DEFAULT 'FRESH',
    observed_at TEXT NOT NULL,
    valid_until TEXT NULL,
    content_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (offer_id, version_no)
);

CREATE TABLE IF NOT EXISTS menu_snapshot (
    menu_snapshot_id TEXT NOT NULL PRIMARY KEY,
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    fulfillment_type TEXT NOT NULL,
    snapshot_version INTEGER NOT NULL DEFAULT 1,
    is_current INTEGER NOT NULL DEFAULT 1,
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    workflow_state TEXT NOT NULL DEFAULT 'DRAFT',
    freshness_state TEXT NOT NULL DEFAULT 'FRESH',
    observed_at TEXT NOT NULL,
    published_at TEXT NULL,
    withdrawn_at TEXT NULL,
    withdraw_reason TEXT NULL,
    item_count INTEGER NOT NULL DEFAULT 0,
    has_structured_menu INTEGER NOT NULL DEFAULT 0,
    menu_image_count INTEGER NOT NULL DEFAULT 0,
    manifest_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (branch_id, channel, fulfillment_type, snapshot_version)
);

CREATE TABLE IF NOT EXISTS menu_snapshot_entry (
    snapshot_entry_id TEXT NOT NULL PRIMARY KEY,
    menu_snapshot_id TEXT NOT NULL REFERENCES menu_snapshot(menu_snapshot_id),
    menu_item_id TEXT NOT NULL REFERENCES menu_item(menu_item_id),
    menu_item_revision_id TEXT NOT NULL REFERENCES menu_item_revision(menu_item_revision_id),
    offer_id TEXT NOT NULL REFERENCES offer(offer_id),
    offer_version_id TEXT NOT NULL REFERENCES offer_version(offer_version_id),
    sort_order INTEGER NOT NULL DEFAULT 0,
    UNIQUE (menu_snapshot_id, offer_id)
);

CREATE TABLE IF NOT EXISTS external_mapping (
    mapping_id TEXT NOT NULL PRIMARY KEY,
    provider TEXT NOT NULL,
    external_entity_type TEXT NOT NULL,
    external_id TEXT NOT NULL,
    branch_scope_id TEXT NOT NULL DEFAULT '',
    internal_entity_type TEXT NOT NULL,
    internal_entity_id TEXT NOT NULL,
    external_url TEXT NULL,
    external_name TEXT NULL,
    confidence TEXT NOT NULL DEFAULT '1.000',
    review_status TEXT NOT NULL DEFAULT 'AUTO_MATCHED',
    evidence_json TEXT NULL,
    source_record_id TEXT NULL REFERENCES source_record(source_record_id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (provider, external_entity_type, external_id, branch_scope_id)
);

CREATE TABLE IF NOT EXISTS branch_rating (
    branch_rating_id TEXT NOT NULL PRIMARY KEY,
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    rating_score TEXT NULL,
    rating_scale TEXT NOT NULL DEFAULT '5.00',
    rating_count INTEGER NULL,
    rating_breakdown_json TEXT NULL,
    price_level TEXT NULL,
    delivery_fee_text TEXT NULL,
    delivery_time_text TEXT NULL,
    is_current INTEGER NOT NULL DEFAULT 1,
    content_sha256 TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (branch_id, channel, content_sha256)
);

CREATE TABLE IF NOT EXISTS menu_item_rating (
    menu_item_rating_id TEXT NOT NULL PRIMARY KEY,
    menu_item_id TEXT NOT NULL REFERENCES menu_item(menu_item_id),
    offer_id TEXT NULL REFERENCES offer(offer_id),
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    rating_score TEXT NULL,
    thumbs_up_pct TEXT NULL,
    rating_count INTEGER NULL,
    likes_count INTEGER NULL,
    dislikes_count INTEGER NULL,
    popularity_badge TEXT NULL,
    raw_rating_text TEXT NULL,
    is_current INTEGER NOT NULL DEFAULT 1,
    content_sha256 TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (menu_item_id, channel, content_sha256)
);

CREATE TABLE IF NOT EXISTS merchant_review (
    review_id TEXT NOT NULL PRIMARY KEY,
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    external_review_id TEXT NOT NULL,
    author_name TEXT NULL,
    author_profile_url TEXT NULL,
    rating_score TEXT NULL,
    review_text TEXT NULL,
    language TEXT NULL,
    published_at TEXT NULL,
    published_relative TEXT NULL,
    likes_count INTEGER NULL,
    owner_reply_text TEXT NULL,
    owner_reply_at TEXT NULL,
    mentioned_dishes_json TEXT NULL,
    photo_urls_json TEXT NULL,
    content_sha256 TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (source_id, branch_id, external_review_id)
);

CREATE TABLE IF NOT EXISTS menu_image (
    menu_image_id TEXT NOT NULL PRIMARY KEY,
    branch_id TEXT NOT NULL REFERENCES branch(branch_id),
    channel TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES source(source_id),
    source_record_id TEXT NOT NULL REFERENCES source_record(source_record_id),
    image_category TEXT NOT NULL DEFAULT 'MENU',
    caption TEXT NULL,
    source_url TEXT NOT NULL,
    local_rel_path TEXT NOT NULL,
    object_key TEXT NOT NULL,
    storage_backend TEXT NOT NULL DEFAULT 'filesystem',
    content_sha256 TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    width_px INTEGER NULL,
    height_px INTEGER NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (branch_id, channel, content_sha256)
);

CREATE TABLE IF NOT EXISTS scrape_checkpoint (
    checkpoint_id TEXT NOT NULL PRIMARY KEY,
    platform TEXT NOT NULL,
    target_key TEXT NOT NULL,
    branch_id TEXT NULL,
    target_name TEXT NULL,
    target_url TEXT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    items_count INTEGER NOT NULL DEFAULT 0,
    reviews_count INTEGER NOT NULL DEFAULT 0,
    images_count INTEGER NOT NULL DEFAULT 0,
    error_code TEXT NULL,
    error_message TEXT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (platform, target_key)
);

CREATE INDEX IF NOT EXISTS idx_branch_suburb ON branch(suburb, postcode);
CREATE INDEX IF NOT EXISTS idx_menu_item_branch ON menu_item(branch_id);
CREATE INDEX IF NOT EXISTS idx_offer_branch_channel ON offer(branch_id, channel);
CREATE INDEX IF NOT EXISTS idx_mrev_branch_channel ON merchant_review(branch_id, channel);
CREATE INDEX IF NOT EXISTS idx_mimg_branch_channel ON menu_image(branch_id, channel);
"""


def _iso_utc(dt: datetime | None = None) -> str:
    d = dt or datetime.now(timezone.utc)
    if d.tzinfo is not None:
        d = d.astimezone(timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _mysql_dt(iso_str: str | None) -> str | None:
    if not iso_str:
        return None
    return iso_str.replace("T", " ").replace("Z", "")[:26]


def _sha256_json(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _norm_item_key(name: str, category: str | None = None) -> str:
    base = f"{(category or '').strip().lower()}::{name.strip().lower()}"
    base = re.sub(r"\s+", " ", base)
    if len(base) <= 240:
        return base
    return base[:170] + "::" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


def _deterministic_uuid(namespace: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"large-lunch-model:{namespace}:{key}"))


def _dec_str(val: Decimal | None) -> str | None:
    return str(val) if val is not None else None


class LocalSQLiteDatabase:
    """Zero-config local SQLite catalog database aligned with Flyway V1+V2 MySQL schema."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = (db_path or DEFAULT_SQLITE_PATH).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def run_migrations(self) -> list[str]:
        with self.connection() as conn:
            conn.executescript(SQLITE_SCHEMA_SQL)
            now = _iso_utc()
            conn.execute(
                "INSERT OR IGNORE INTO catalog_state (state_id, catalog_revision, updated_at) VALUES (1, 1, ?)",
                (now,),
            )
            self._ensure_sources(conn)
        return ["sqlite_v1_v2_schema"]

    def _ensure_sources(self, conn: sqlite3.Connection) -> None:
        now = _iso_utc()
        for src in SOURCE_DEFINITIONS.values():
            conn.execute(
                """
                INSERT INTO source (
                    source_id, source_type, provider, terms_url, terms_checked_at,
                    fetch_allowed, storage_allowed, display_allowed, llm_processing_allowed,
                    retention_policy, attribution_rules, redistribution_allowed, refresh_policy,
                    owner, status, revision, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'local-operator', 'ACTIVE', 1, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    terms_url = excluded.terms_url,
                    updated_at = excluded.updated_at
                """,
                (
                    src["source_id"],
                    src["source_type"],
                    src["provider"],
                    src["terms_url"],
                    now,
                    src["fetch_allowed"],
                    src["storage_allowed"],
                    src["display_allowed"],
                    src["llm_processing_allowed"],
                    src["retention_policy"],
                    src["attribution_rules"],
                    src["redistribution_allowed"],
                    src["refresh_policy"],
                    now,
                    now,
                ),
            )

    def get_canonical_branches(self, suburb: str | None = None) -> list[dict[str, Any]]:
        with self.connection() as conn:
            if suburb:
                rows = conn.execute(
                    """
                    SELECT branch_id, restaurant_id, name_original, name_en, aliases_json,
                           area_id, address_full, suburb, postcode, latitude, longitude,
                           venue_type, cuisine_tags_json, google_maps_url
                    FROM branch
                    WHERE LOWER(suburb) = LOWER(?)
                    ORDER BY name_original
                    """,
                    (suburb,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT branch_id, restaurant_id, name_original, name_en, aliases_json,
                           area_id, address_full, suburb, postcode, latitude, longitude,
                           venue_type, cuisine_tags_json, google_maps_url
                    FROM branch
                    ORDER BY name_original
                    """
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["aliases"] = json.loads(d["aliases_json"]) if d.get("aliases_json") else []
                d["cuisine_tags"] = json.loads(d["cuisine_tags_json"]) if d.get("cuisine_tags_json") else []
                out.append(d)
            return out

    def upsert_place(self, place: ScrapedPlace, target_branch_id: str | None = None) -> dict[str, Any]:
        src_def = SOURCE_DEFINITIONS[place.platform]
        source_id = src_def["source_id"]
        place.name_original = html.unescape(place.name_original)
        for it in place.menu_items:
            it.name_original = html.unescape(it.name_original)
            if it.description:
                it.description = html.unescape(it.description)
        now = _iso_utc()
        observed_at = _iso_utc(place.observed_at)

        with self.connection() as conn:
            self._ensure_sources(conn)

            place_payload = place.model_dump(mode="json")
            sr_sha = _sha256_json(
                {
                    "platform": place.platform,
                    "external_id": place.external_id,
                    "name": place.name_original,
                    "items_count": len(place.menu_items),
                    "reviews_count": len(place.reviews),
                    "images_count": len(place.menu_images),
                    "rating": place_payload.get("store_rating"),
                }
            )
            source_record_id = _deterministic_uuid("source_record", f"{source_id}:{place.external_id}:{sr_sha}")
            conn.execute(
                """
                INSERT INTO source_record (
                    source_record_id, source_id, external_id, source_url,
                    observed_at, received_at, content_sha256, parser_version, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_record_id) DO UPDATE SET
                    observed_at = excluded.observed_at,
                    metadata_json = excluded.metadata_json
                """,
                (
                    source_record_id,
                    source_id,
                    place.external_id,
                    place.external_url[:1024] if place.external_url else None,
                    observed_at,
                    now,
                    sr_sha,
                    place.parser_version,
                    json.dumps(place.raw_metadata, ensure_ascii=False, default=str),
                    now,
                ),
            )

            # Resolve or create Restaurant + Branch
            branch_id = target_branch_id or place.matched_branch_id
            if not branch_id:
                row = conn.execute(
                    """
                    SELECT internal_entity_id FROM external_mapping
                    WHERE provider = ? AND external_entity_type = 'BRANCH'
                      AND external_id = ? AND branch_scope_id = ''
                    """,
                    (place.platform, place.external_id),
                ).fetchone()
                if row:
                    branch_id = row["internal_entity_id"]

            if not branch_id:
                branch_id = _deterministic_uuid("branch", f"{place.platform}:{place.external_id}")
                restaurant_id = _deterministic_uuid("restaurant", f"{place.platform}:{place.external_id}")
                conn.execute(
                    """
                    INSERT INTO restaurant (restaurant_id, name_original, name_en, aliases_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(restaurant_id) DO UPDATE SET
                        name_original = excluded.name_original,
                        name_en = COALESCE(excluded.name_en, restaurant.name_en),
                        updated_at = excluded.updated_at
                    """,
                    (
                        restaurant_id,
                        place.name_original[:255],
                        place.name_en[:255] if place.name_en else None,
                        json.dumps(place.aliases, ensure_ascii=False) if place.aliases else None,
                        now,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO branch (
                        branch_id, restaurant_id, name_original, name_en, aliases_json,
                        area_id, suburb, state, postcode, country, address_full, timezone,
                        latitude, longitude, coord_source,
                        venue_type, cuisine_tags_json, phone, website_url, google_maps_url,
                        opening_hours_json, dine_in_status, delivery_status, pickup_status,
                        price_level, business_status, workflow_state, freshness_state,
                        observed_at, created_at, updated_at
                    ) VALUES (
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, 'Australia/Sydney',
                        ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, 'DRAFT', 'FRESH',
                        ?, ?, ?
                    )
                    ON CONFLICT(branch_id) DO UPDATE SET
                        name_original = excluded.name_original,
                        area_id = COALESCE(excluded.area_id, branch.area_id),
                        suburb = COALESCE(excluded.suburb, branch.suburb),
                        postcode = COALESCE(excluded.postcode, branch.postcode),
                        address_full = COALESCE(excluded.address_full, branch.address_full),
                        latitude = COALESCE(excluded.latitude, branch.latitude),
                        longitude = COALESCE(excluded.longitude, branch.longitude),
                        cuisine_tags_json = COALESCE(excluded.cuisine_tags_json, branch.cuisine_tags_json),
                        phone = COALESCE(excluded.phone, branch.phone),
                        website_url = COALESCE(excluded.website_url, branch.website_url),
                        google_maps_url = COALESCE(excluded.google_maps_url, branch.google_maps_url),
                        opening_hours_json = COALESCE(excluded.opening_hours_json, branch.opening_hours_json),
                        dine_in_status = CASE WHEN excluded.dine_in_status != 'UNKNOWN' THEN excluded.dine_in_status ELSE branch.dine_in_status END,
                        delivery_status = CASE WHEN excluded.delivery_status != 'UNKNOWN' THEN excluded.delivery_status ELSE branch.delivery_status END,
                        pickup_status = CASE WHEN excluded.pickup_status != 'UNKNOWN' THEN excluded.pickup_status ELSE branch.pickup_status END,
                        price_level = COALESCE(excluded.price_level, branch.price_level),
                        observed_at = excluded.observed_at,
                        updated_at = excluded.updated_at
                    """,
                    (
                        branch_id,
                        restaurant_id,
                        place.name_original[:255],
                        place.name_en[:255] if place.name_en else None,
                        json.dumps(place.aliases, ensure_ascii=False) if place.aliases else None,
                        place.area_id,
                        place.suburb,
                        place.state,
                        place.postcode,
                        place.country,
                        place.address_full[:512] if place.address_full else None,
                        _dec_str(place.latitude),
                        _dec_str(place.longitude),
                        place.platform if place.latitude is not None else None,
                        place.venue_type,
                        json.dumps(place.cuisine_tags, ensure_ascii=False) if place.cuisine_tags else None,
                        place.phone[:64] if place.phone else None,
                        place.website_url[:1024] if place.website_url else None,
                        place.external_url[:1024] if place.platform == "GOOGLE_MAPS" else None,
                        json.dumps(place.opening_hours, ensure_ascii=False) if place.opening_hours else None,
                        place.dine_in_status,
                        place.delivery_status,
                        place.pickup_status,
                        place.price_level[:32] if place.price_level else None,
                        place.business_status,
                        observed_at,
                        now,
                        now,
                    ),
                )
            else:
                if place.platform in ("UBER_EATS", "DOORDASH", "HUNGRYPANDA"):
                    conn.execute(
                        "UPDATE branch SET delivery_status = 'SUPPORTED', updated_at = ? WHERE branch_id = ?",
                        (now, branch_id),
                    )

            # ExternalMapping
            mapping_id = _deterministic_uuid("ext_map_branch", f"{place.platform}:{place.external_id}")
            conn.execute(
                """
                INSERT INTO external_mapping (
                    mapping_id, provider, external_entity_type, external_id, branch_scope_id,
                    internal_entity_type, internal_entity_id, external_url, external_name,
                    confidence, review_status, evidence_json, source_record_id, created_at, updated_at
                ) VALUES (?, ?, 'BRANCH', ?, '', 'BRANCH', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider, external_entity_type, external_id, branch_scope_id) DO UPDATE SET
                    internal_entity_id = excluded.internal_entity_id,
                    external_url = excluded.external_url,
                    external_name = excluded.external_name,
                    confidence = excluded.confidence,
                    review_status = excluded.review_status,
                    evidence_json = excluded.evidence_json,
                    source_record_id = excluded.source_record_id,
                    updated_at = excluded.updated_at
                """,
                (
                    mapping_id,
                    place.platform,
                    place.external_id[:255],
                    branch_id,
                    place.external_url[:1024] if place.external_url else None,
                    place.name_original[:255],
                    str(place.match_confidence if place.match_confidence is not None else Decimal("1.000")),
                    place.match_review_status or ("VERIFIED" if place.platform == "GOOGLE_MAPS" else "AUTO_MATCHED"),
                    json.dumps(place.match_evidence, ensure_ascii=False) if place.match_evidence else None,
                    source_record_id,
                    now,
                    now,
                ),
            )

            # Store Rating
            if place.store_rating and (
                place.store_rating.rating_score is not None or place.store_rating.rating_count is not None
            ):
                sr_obj = place.store_rating
                br_sha = _sha256_json(sr_obj.model_dump(mode="json"))
                br_id = _deterministic_uuid("branch_rating", f"{branch_id}:{place.platform}:{br_sha}")
                conn.execute(
                    "UPDATE branch_rating SET is_current = 0 WHERE branch_id = ? AND channel = ?",
                    (branch_id, place.platform),
                )
                conn.execute(
                    """
                    INSERT INTO branch_rating (
                        branch_rating_id, branch_id, channel, source_id, source_record_id,
                        rating_score, rating_scale, rating_count, rating_breakdown_json,
                        price_level, delivery_fee_text, delivery_time_text,
                        is_current, content_sha256, observed_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                    ON CONFLICT(branch_id, channel, content_sha256) DO UPDATE SET
                        is_current = 1,
                        source_record_id = excluded.source_record_id,
                        observed_at = excluded.observed_at,
                        updated_at = excluded.updated_at
                    """,
                    (
                        br_id,
                        branch_id,
                        place.platform,
                        source_id,
                        source_record_id,
                        _dec_str(sr_obj.rating_score),
                        _dec_str(sr_obj.rating_scale),
                        sr_obj.rating_count,
                        json.dumps(sr_obj.rating_breakdown) if sr_obj.rating_breakdown else None,
                        sr_obj.price_level[:32] if sr_obj.price_level else None,
                        sr_obj.delivery_fee_text[:64] if sr_obj.delivery_fee_text else None,
                        sr_obj.delivery_time_text[:64] if sr_obj.delivery_time_text else None,
                        br_sha,
                        observed_at,
                        now,
                        now,
                    ),
                )

            # Menu items, revisions, offers, offer versions, item ratings
            snapshot_entries: list[tuple[str, str, str, str, int]] = []
            for idx, item in enumerate(place.menu_items):
                norm_key = _norm_item_key(item.name_original, item.category_name)
                menu_item_id = _deterministic_uuid("menu_item", f"{branch_id}:{norm_key}")
                conn.execute(
                    """
                    INSERT INTO menu_item (
                        menu_item_id, branch_id, name_original, name_en, category_name, normalized_key,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(branch_id, normalized_key) DO UPDATE SET
                        name_original = excluded.name_original,
                        name_en = COALESCE(excluded.name_en, menu_item.name_en),
                        category_name = COALESCE(excluded.category_name, menu_item.category_name),
                        updated_at = excluded.updated_at
                    """,
                    (
                        menu_item_id,
                        branch_id,
                        item.name_original[:255],
                        item.name_en[:255] if item.name_en else None,
                        item.category_name[:255] if item.category_name else None,
                        norm_key,
                        now,
                        now,
                    ),
                )
                menu_item_id = conn.execute(
                    "SELECT menu_item_id FROM menu_item WHERE branch_id = ? AND normalized_key = ?",
                    (branch_id, norm_key),
                ).fetchone()["menu_item_id"]

                rev_payload = {
                    "name_original": item.name_original,
                    "name_en": item.name_en,
                    "category_name": item.category_name,
                    "description": item.description,
                    "dietary_tags": item.dietary_tags,
                    "image_url": item.image_url,
                }
                rev_sha = _sha256_json(rev_payload)
                ex_rev = conn.execute(
                    "SELECT menu_item_revision_id FROM menu_item_revision WHERE menu_item_id = ? AND content_sha256 = ? LIMIT 1",
                    (menu_item_id, rev_sha),
                ).fetchone()
                if ex_rev:
                    rev_id = ex_rev["menu_item_revision_id"]
                else:
                    next_rev = conn.execute(
                        "SELECT COALESCE(MAX(revision_no), 0) + 1 AS nr FROM menu_item_revision WHERE menu_item_id = ?",
                        (menu_item_id,),
                    ).fetchone()["nr"]
                    rev_id = _deterministic_uuid("mir", f"{menu_item_id}:{next_rev}:{rev_sha}")
                    dietary_facts = {t: "CONFIRMED_PRESENT" for t in item.dietary_tags} if item.dietary_tags else None
                    conn.execute(
                        """
                        INSERT INTO menu_item_revision (
                            menu_item_revision_id, menu_item_id, revision_no,
                            name_original, name_en, category_name, description,
                            dietary_facts_json, image_url, source_record_id,
                            content_sha256, workflow_state, observed_at, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?)
                        """,
                        (
                            rev_id,
                            menu_item_id,
                            next_rev,
                            item.name_original[:255],
                            item.name_en[:255] if item.name_en else None,
                            item.category_name[:255] if item.category_name else None,
                            item.description,
                            json.dumps(dietary_facts, ensure_ascii=False) if dietary_facts else None,
                            item.image_url[:1024] if item.image_url else None,
                            source_record_id,
                            rev_sha,
                            observed_at,
                            now,
                        ),
                    )
                conn.execute(
                    "UPDATE menu_item SET current_revision_id = ? WHERE menu_item_id = ?",
                    (rev_id, menu_item_id),
                )

                variant_key = (item.variant_key or "REGULAR")[:128]
                offer_id = _deterministic_uuid(
                    "offer", f"{menu_item_id}:{place.platform}:{place.fulfillment_type}:{variant_key}"
                )
                conn.execute(
                    """
                    INSERT INTO offer (
                        offer_id, menu_item_id, branch_id, channel, fulfillment_type,
                        variant_key, variant_label, external_item_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(menu_item_id, channel, fulfillment_type, variant_key) DO UPDATE SET
                        variant_label = COALESCE(excluded.variant_label, offer.variant_label),
                        external_item_id = COALESCE(excluded.external_item_id, offer.external_item_id),
                        updated_at = excluded.updated_at
                    """,
                    (
                        offer_id,
                        menu_item_id,
                        branch_id,
                        place.platform,
                        place.fulfillment_type,
                        variant_key,
                        item.variant_label[:255] if item.variant_label else None,
                        item.external_item_id[:255] if item.external_item_id else None,
                        now,
                        now,
                    ),
                )
                offer_id = conn.execute(
                    "SELECT offer_id FROM offer WHERE menu_item_id = ? AND channel = ? AND fulfillment_type = ? AND variant_key = ?",
                    (menu_item_id, place.platform, place.fulfillment_type, variant_key),
                ).fetchone()["offer_id"]

                opt_groups_dump = [g.model_dump(mode="json") for g in item.option_groups]
                ov_payload = {
                    "base_price": _dec_str(item.base_price),
                    "currency": item.currency,
                    "tax_status": item.tax_status,
                    "option_groups": opt_groups_dump,
                    "availability": item.availability,
                    "delivery_fee": _dec_str(place.delivery_fee),
                    "service_fee": _dec_str(place.service_fee),
                }
                ov_sha = _sha256_json(ov_payload)
                ex_ov = conn.execute(
                    "SELECT offer_version_id FROM offer_version WHERE offer_id = ? AND content_sha256 = ? LIMIT 1",
                    (offer_id, ov_sha),
                ).fetchone()
                if ex_ov:
                    ov_id = ex_ov["offer_version_id"]
                else:
                    next_ver = conn.execute(
                        "SELECT COALESCE(MAX(version_no), 0) + 1 AS nv FROM offer_version WHERE offer_id = ?",
                        (offer_id,),
                    ).fetchone()["nv"]
                    ov_id = _deterministic_uuid("ov", f"{offer_id}:{next_ver}:{ov_sha}")
                    conn.execute(
                        """
                        INSERT INTO offer_version (
                            offer_version_id, offer_id, version_no, base_price, currency,
                            tax_status, budget_scope, option_groups_json, availability,
                            availability_evidence_type, delivery_fee, service_fee,
                            source_record_id, workflow_state, freshness_state,
                            observed_at, content_sha256, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 'MENU_SUBTOTAL', ?, ?, ?, ?, ?, ?, 'DRAFT', 'FRESH', ?, ?, ?)
                        """,
                        (
                            ov_id,
                            offer_id,
                            next_ver,
                            _dec_str(item.base_price),
                            item.currency[:3],
                            item.tax_status,
                            json.dumps(opt_groups_dump, ensure_ascii=False) if opt_groups_dump else None,
                            item.availability,
                            item.availability_evidence_type,
                            _dec_str(place.delivery_fee),
                            _dec_str(place.service_fee),
                            source_record_id,
                            observed_at,
                            ov_sha,
                            now,
                        ),
                    )
                conn.execute(
                    "UPDATE offer SET current_offer_version_id = ? WHERE offer_id = ?",
                    (ov_id, offer_id),
                )

                # Dish Rating
                if item.rating and any(
                    getattr(item.rating, f) is not None
                    for f in ("rating_score", "thumbs_up_pct", "rating_count", "likes_count", "popularity_badge", "raw_rating_text")
                ):
                    irat = item.rating
                    ir_sha = _sha256_json(irat.model_dump(mode="json"))
                    ir_id = _deterministic_uuid("item_rating", f"{menu_item_id}:{place.platform}:{ir_sha}")
                    conn.execute(
                        "UPDATE menu_item_rating SET is_current = 0 WHERE menu_item_id = ? AND channel = ?",
                        (menu_item_id, place.platform),
                    )
                    conn.execute(
                        """
                        INSERT INTO menu_item_rating (
                            menu_item_rating_id, menu_item_id, offer_id, branch_id, channel,
                            source_id, source_record_id, rating_score, thumbs_up_pct,
                            rating_count, likes_count, dislikes_count, popularity_badge,
                            raw_rating_text, is_current, content_sha256, observed_at, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                        ON CONFLICT(menu_item_id, channel, content_sha256) DO UPDATE SET
                            is_current = 1,
                            offer_id = excluded.offer_id,
                            observed_at = excluded.observed_at,
                            updated_at = excluded.updated_at
                        """,
                        (
                            ir_id,
                            menu_item_id,
                            offer_id,
                            branch_id,
                            place.platform,
                            source_id,
                            source_record_id,
                            _dec_str(irat.rating_score),
                            _dec_str(irat.thumbs_up_pct),
                            irat.rating_count,
                            irat.likes_count,
                            irat.dislikes_count,
                            irat.popularity_badge[:64] if irat.popularity_badge else None,
                            irat.raw_rating_text[:128] if irat.raw_rating_text else None,
                            ir_sha,
                            observed_at,
                            now,
                            now,
                        ),
                    )

                snapshot_entries.append((menu_item_id, rev_id, offer_id, ov_id, idx))

            # Menu Images
            saved_images = 0
            for img in place.menu_images:
                if not img.content_sha256 or not img.local_rel_path:
                    continue
                img_id = _deterministic_uuid("menu_image", f"{branch_id}:{place.platform}:{img.content_sha256}")
                conn.execute(
                    """
                    INSERT INTO menu_image (
                        menu_image_id, branch_id, channel, source_id, source_record_id,
                        image_category, caption, source_url, local_rel_path, object_key,
                        storage_backend, content_sha256, mime_type, file_size_bytes,
                        width_px, height_px, sort_order, observed_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'filesystem', ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(branch_id, channel, content_sha256) DO UPDATE SET
                        caption = COALESCE(excluded.caption, menu_image.caption),
                        observed_at = excluded.observed_at
                    """,
                    (
                        img_id,
                        branch_id,
                        place.platform,
                        source_id,
                        source_record_id,
                        img.image_category[:32],
                        img.caption[:512] if img.caption else None,
                        img.source_url[:2048],
                        img.local_rel_path[:512],
                        (img.object_key or img.local_rel_path)[:512],
                        img.content_sha256,
                        (img.mime_type or "image/jpeg")[:64],
                        img.file_size_bytes or 0,
                        img.width_px,
                        img.height_px,
                        img.sort_order,
                        observed_at,
                        now,
                    ),
                )
                saved_images += 1

            # MenuSnapshot
            manifest_sha = _sha256_json(
                {
                    "entries": [(m, r, o, v) for (m, r, o, v, _) in snapshot_entries],
                    "images": [img.content_sha256 for img in place.menu_images if img.content_sha256],
                }
            )
            ex_ms = conn.execute(
                """
                SELECT menu_snapshot_id FROM menu_snapshot
                WHERE branch_id = ? AND channel = ? AND fulfillment_type = ? AND manifest_sha256 = ?
                LIMIT 1
                """,
                (branch_id, place.platform, place.fulfillment_type, manifest_sha),
            ).fetchone()
            if not ex_ms:
                conn.execute(
                    "UPDATE menu_snapshot SET is_current = 0 WHERE branch_id = ? AND channel = ? AND fulfillment_type = ?",
                    (branch_id, place.platform, place.fulfillment_type),
                )
                next_sv = conn.execute(
                    """
                    SELECT COALESCE(MAX(snapshot_version), 0) + 1 AS nsv
                    FROM menu_snapshot
                    WHERE branch_id = ? AND channel = ? AND fulfillment_type = ?
                    """,
                    (branch_id, place.platform, place.fulfillment_type),
                ).fetchone()["nsv"]
                ms_id = _deterministic_uuid(
                    "ms", f"{branch_id}:{place.platform}:{place.fulfillment_type}:{next_sv}:{manifest_sha}"
                )
                conn.execute(
                    """
                    INSERT INTO menu_snapshot (
                        menu_snapshot_id, branch_id, channel, fulfillment_type, snapshot_version,
                        is_current, source_record_id, workflow_state, freshness_state,
                        observed_at, item_count, has_structured_menu, menu_image_count,
                        manifest_sha256, created_at
                    ) VALUES (?, ?, ?, ?, ?, 1, ?, 'DRAFT', 'FRESH', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ms_id,
                        branch_id,
                        place.platform,
                        place.fulfillment_type,
                        next_sv,
                        source_record_id,
                        observed_at,
                        len(snapshot_entries),
                        1 if len(snapshot_entries) > 0 else 0,
                        saved_images,
                        manifest_sha,
                        now,
                    ),
                )
                seen_offers: set[str] = set()
                for m_id, r_id, o_id, v_id, sort_idx in snapshot_entries:
                    if o_id in seen_offers:
                        continue
                    seen_offers.add(o_id)
                    se_id = _deterministic_uuid("mse", f"{ms_id}:{o_id}")
                    conn.execute(
                        """
                        INSERT INTO menu_snapshot_entry (
                            snapshot_entry_id, menu_snapshot_id, menu_item_id,
                            menu_item_revision_id, offer_id, offer_version_id, sort_order
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (se_id, ms_id, m_id, r_id, o_id, v_id, sort_idx),
                    )

            # Merchant Reviews
            saved_reviews = 0
            for rev in place.reviews:
                rev_sha = _sha256_json(
                    {
                        "author": rev.author_name,
                        "rating": _dec_str(rev.rating_score),
                        "text": (rev.review_text or "")[:500],
                        "rel": rev.published_relative,
                    }
                )
                ext_rev_id = (rev.external_review_id or rev_sha[:32])[:255]
                review_id = _deterministic_uuid("review", f"{source_id}:{branch_id}:{ext_rev_id}")
                conn.execute(
                    """
                    INSERT INTO merchant_review (
                        review_id, branch_id, channel, source_id, source_record_id,
                        external_review_id, author_name, author_profile_url, rating_score,
                        review_text, language, published_at, published_relative,
                        likes_count, owner_reply_text, owner_reply_at,
                        mentioned_dishes_json, photo_urls_json, content_sha256, observed_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_id, branch_id, external_review_id) DO UPDATE SET
                        review_text = COALESCE(excluded.review_text, merchant_review.review_text),
                        likes_count = COALESCE(excluded.likes_count, merchant_review.likes_count),
                        owner_reply_text = COALESCE(excluded.owner_reply_text, merchant_review.owner_reply_text),
                        observed_at = excluded.observed_at
                    """,
                    (
                        review_id,
                        branch_id,
                        place.platform,
                        source_id,
                        source_record_id,
                        ext_rev_id,
                        rev.author_name[:255] if rev.author_name else None,
                        rev.author_profile_url[:1024] if rev.author_profile_url else None,
                        _dec_str(rev.rating_score),
                        rev.review_text,
                        rev.language[:16] if rev.language else None,
                        _iso_utc(rev.published_at) if rev.published_at else None,
                        rev.published_relative[:64] if rev.published_relative else None,
                        rev.likes_count,
                        rev.owner_reply_text,
                        _iso_utc(rev.owner_reply_at) if rev.owner_reply_at else None,
                        json.dumps(rev.mentioned_dishes, ensure_ascii=False) if rev.mentioned_dishes else None,
                        json.dumps(rev.photo_urls, ensure_ascii=False) if rev.photo_urls else None,
                        rev_sha,
                        observed_at,
                        now,
                    ),
                )
                saved_reviews += 1

            conn.execute(
                "UPDATE catalog_state SET catalog_revision = catalog_revision + 1, updated_at = ? WHERE state_id = 1",
                (now,),
            )

            return {
                "branch_id": branch_id,
                "items": len(snapshot_entries),
                "reviews": saved_reviews,
                "images": saved_images,
            }

    def record_checkpoint(
        self,
        platform: str,
        target_key: str,
        status: str,
        branch_id: str | None = None,
        target_name: str | None = None,
        target_url: str | None = None,
        items_count: int = 0,
        reviews_count: int = 0,
        images_count: int = 0,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        cp_id = _deterministic_uuid("checkpoint", f"{platform}:{target_key}")
        now = _iso_utc()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO scrape_checkpoint (
                    checkpoint_id, platform, target_key, branch_id, target_name, target_url,
                    status, items_count, reviews_count, images_count,
                    error_code, error_message, attempts, last_run_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(platform, target_key) DO UPDATE SET
                    branch_id = COALESCE(excluded.branch_id, scrape_checkpoint.branch_id),
                    target_name = COALESCE(excluded.target_name, scrape_checkpoint.target_name),
                    target_url = COALESCE(excluded.target_url, scrape_checkpoint.target_url),
                    status = excluded.status,
                    items_count = excluded.items_count,
                    reviews_count = excluded.reviews_count,
                    images_count = excluded.images_count,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message,
                    attempts = scrape_checkpoint.attempts + 1,
                    last_run_at = excluded.last_run_at,
                    updated_at = excluded.updated_at
                """,
                (
                    cp_id,
                    platform,
                    target_key[:255],
                    branch_id,
                    target_name[:255] if target_name else None,
                    target_url[:1024] if target_url else None,
                    status,
                    items_count,
                    reviews_count,
                    images_count,
                    error_code[:64] if error_code else None,
                    error_message,
                    now,
                    now,
                    now,
                ),
            )

    def get_summary_counts(self) -> dict[str, Any]:
        with self.connection() as conn:
            tables = [
                "source",
                "source_record",
                "restaurant",
                "branch",
                "menu_item",
                "menu_item_revision",
                "offer",
                "offer_version",
                "menu_snapshot",
                "external_mapping",
                "branch_rating",
                "menu_item_rating",
                "merchant_review",
                "menu_image",
            ]
            counts: dict[str, Any] = {"sqlite_path": str(self.db_path)}
            for t in tables:
                counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            counts["branches_by_suburb"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT area_id, suburb, COUNT(*) AS branches FROM branch GROUP BY area_id, suburb ORDER BY area_id"
                ).fetchall()
            ]
            counts["offers_by_channel"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT channel, COUNT(DISTINCT branch_id) AS branches, COUNT(*) AS offers FROM offer GROUP BY channel"
                ).fetchall()
            ]
            counts["ratings_by_channel"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT channel, COUNT(*) AS store_ratings FROM branch_rating WHERE is_current = 1 GROUP BY channel"
                ).fetchall()
            ]
            counts["item_ratings_by_channel"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT channel, COUNT(*) AS dish_ratings FROM menu_item_rating WHERE is_current = 1 GROUP BY channel"
                ).fetchall()
            ]
            counts["reviews_by_channel"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT channel, COUNT(*) AS reviews FROM merchant_review GROUP BY channel"
                ).fetchall()
            ]
            counts["images_by_channel"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT channel, COUNT(*) AS images FROM menu_image GROUP BY channel"
                ).fetchall()
            ]
            return counts

    def export_mysql_sql(self, output_path: Path | None = None, db_name: str = "large_lunch_local") -> Path:
        """Export a complete MySQL 8.0/8.4 compatible .sql script (Flyway V1+V2 DDL + all rows)."""
        out = (output_path or DEFAULT_MYSQL_EXPORT_PATH).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        dt_cols = {
            "terms_checked_at", "expires_at", "created_at", "updated_at", "observed_at",
            "received_at", "delete_after", "valid_until", "published_at", "withdrawn_at",
            "owner_reply_at", "last_run_at",
        }

        def sql_lit(col: str, val: Any) -> str:
            if val is None:
                return "NULL"
            if isinstance(val, (int, float)):
                return str(val)
            s = str(val)
            if col in dt_cols:
                s = _mysql_dt(s) or s
            escaped = (
                s.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace("\r", "\\r")
                .replace("\n", "\\n")
                .replace("\x00", "")
            )
            return f"'{escaped}'"

        ordered_tables = [
            "catalog_state",
            "source",
            "source_record",
            "restaurant",
            "branch",
            "dish",
            "menu_item",
            "menu_item_revision",
            "offer",
            "offer_version",
            "menu_snapshot",
            "menu_snapshot_entry",
            "external_mapping",
            "branch_rating",
            "menu_item_rating",
            "merchant_review",
            "menu_image",
            "scrape_checkpoint",
        ]

        lines: list[str] = [
            "-- Large-Lunch-Model MySQL 8.0 / 8.4 Export",
            f"-- Generated UTC: {_iso_utc()}",
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
            f"USE `{db_name}`;",
            "SET NAMES utf8mb4;",
            "SET FOREIGN_KEY_CHECKS = 0;",
            "",
        ]
        for sql_file in sorted(MIGRATIONS_DIR.glob("V*.sql")):
            lines.append(f"-- === Migration: {sql_file.name} ===")
            lines.append(sql_file.read_text(encoding="utf-8"))
            lines.append("")

        with self.connection() as conn:
            for tbl in ordered_tables:
                rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
                if not rows:
                    continue
                cols = list(rows[0].keys())
                col_list = ", ".join(f"`{c}`" for c in cols)
                lines.append(f"-- Data for table `{tbl}` ({len(rows)} rows)")
                for r in rows:
                    vals = ", ".join(sql_lit(c, r[c]) for c in cols)
                    lines.append(f"INSERT IGNORE INTO `{tbl}` ({col_list}) VALUES ({vals});")
                lines.append("")

        lines.append("SET FOREIGN_KEY_CHECKS = 1;")
        out.write_text("\n".join(lines), encoding="utf-8")
        return out

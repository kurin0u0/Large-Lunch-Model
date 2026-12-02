from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import re
from typing import Any, Iterator
import uuid

import pymysql
from pymysql.cursors import DictCursor

from .config import DBConfig, MIGRATIONS_DIR, SOURCE_DEFINITIONS, get_db_config
from .models import ScrapedPlace


def _sha256_json(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _to_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _norm_item_key(name: str, category: str | None = None) -> str:
    base = f"{(category or '').strip().lower()}::{name.strip().lower()}"
    base = re.sub(r"\s+", " ", base)
    if len(base) <= 240:
        return base
    return base[:170] + "::" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


def _deterministic_uuid(namespace: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"large-lunch-model:{namespace}:{key}"))


class CatalogDatabase:
    def __init__(self, cfg: DBConfig | None = None) -> None:
        self.cfg = cfg or get_db_config()

    def _connect_raw(self, database: str | None, use_migration_creds: bool = False) -> pymysql.Connection:
        user = self.cfg.migration_user if use_migration_creds else self.cfg.user
        password = self.cfg.migration_password if use_migration_creds else self.cfg.password
        return pymysql.connect(
            host=self.cfg.host,
            port=self.cfg.port,
            user=user,
            password=password,
            database=database,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
            connect_timeout=10,
        )

    @contextmanager
    def connection(self) -> Iterator[pymysql.Connection]:
        conn = self._connect_raw(self.cfg.database, use_migration_creds=False)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def test_connection(self) -> dict[str, Any]:
        conn = self._connect_raw(None, use_migration_creds=True)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION() AS version, @@character_set_server AS charset")
                row = cur.fetchone()
                return dict(row or {})
        finally:
            conn.close()

    def run_migrations(self) -> list[str]:
        """Create database if needed and apply Flyway V*.sql migrations idempotently."""
        conn = self._connect_raw(None, use_migration_creds=True)
        applied: list[str] = []
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{self.cfg.database}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
                )
            conn.commit()
        finally:
            conn.close()

        conn = self._connect_raw(self.cfg.database, use_migration_creds=True)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS _local_migration_history (
                        filename VARCHAR(255) NOT NULL PRIMARY KEY,
                        checksum CHAR(64) NOT NULL,
                        applied_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.commit()

                cur.execute("SELECT filename, checksum FROM _local_migration_history")
                existing = {r["filename"]: r["checksum"] for r in cur.fetchall()}

                sql_files = sorted(MIGRATIONS_DIR.glob("V*.sql"))
                for sql_file in sql_files:
                    content = sql_file.read_text(encoding="utf-8")
                    checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
                    if sql_file.name in existing:
                        continue
                    # Split into statements safely (ignoring comment-only lines)
                    cleaned_lines = [
                        line for line in content.splitlines() if not line.strip().startswith("--")
                    ]
                    statements = [s.strip() for s in "\n".join(cleaned_lines).split(";") if s.strip()]
                    for stmt in statements:
                        cur.execute(stmt)
                    cur.execute(
                        "INSERT INTO _local_migration_history (filename, checksum) VALUES (%s, %s)",
                        (sql_file.name, checksum),
                    )
                    conn.commit()
                    applied.append(sql_file.name)

                # Ensure 4 source registry entries exist
                self._ensure_sources(cur)
                conn.commit()
        finally:
            conn.close()
        return applied

    def _ensure_sources(self, cur: DictCursor) -> None:
        now = _to_naive_utc(datetime.now(timezone.utc))
        for src in SOURCE_DEFINITIONS.values():
            cur.execute(
                """
                INSERT INTO source (
                    source_id, source_type, provider, terms_url, terms_checked_at,
                    fetch_allowed, storage_allowed, display_allowed, llm_processing_allowed,
                    retention_policy, attribution_rules, redistribution_allowed, refresh_policy,
                    owner, status
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    'local-operator', 'ACTIVE'
                )
                ON DUPLICATE KEY UPDATE
                    terms_url = VALUES(terms_url),
                    updated_at = CURRENT_TIMESTAMP(6)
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
                ),
            )

    def get_canonical_branches(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT branch_id, restaurant_id, name_original, name_en, aliases_json,
                           address_full, suburb, postcode, latitude, longitude,
                           venue_type, cuisine_tags_json, google_maps_url
                    FROM branch
                    WHERE suburb = 'Kingsford' OR postcode = '2032'
                    ORDER BY name_original
                    """
                )
                rows = cur.fetchall()
                for r in rows:
                    r["aliases"] = json.loads(r["aliases_json"]) if r.get("aliases_json") else []
                    r["cuisine_tags"] = json.loads(r["cuisine_tags_json"]) if r.get("cuisine_tags_json") else []
                return rows

    def upsert_place(self, place: ScrapedPlace, target_branch_id: str | None = None) -> dict[str, Any]:
        """Idempotently persist a ScrapedPlace (Google Maps canonical or delivery platform enrichment)."""
        src_def = SOURCE_DEFINITIONS[place.platform]
        source_id = src_def["source_id"]
        observed_at = _to_naive_utc(place.observed_at) or _to_naive_utc(datetime.now(timezone.utc))

        with self.connection() as conn:
            with conn.cursor() as cur:
                self._ensure_sources(cur)

                # 1. Create / reuse SourceRecord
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
                cur.execute(
                    """
                    INSERT INTO source_record (
                        source_record_id, source_id, external_id, source_url,
                        observed_at, content_sha256, parser_version, metadata_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        observed_at = VALUES(observed_at),
                        metadata_json = VALUES(metadata_json)
                    """,
                    (
                        source_record_id,
                        source_id,
                        place.external_id,
                        place.external_url[:1024] if place.external_url else None,
                        observed_at,
                        sr_sha,
                        place.parser_version,
                        json.dumps(place.raw_metadata, ensure_ascii=False, default=str),
                    ),
                )

                # 2. Resolve or create Restaurant + Branch
                branch_id = target_branch_id or place.matched_branch_id
                if not branch_id:
                    # Check existing external_mapping first
                    cur.execute(
                        """
                        SELECT internal_entity_id FROM external_mapping
                        WHERE provider = %s AND external_entity_type = 'BRANCH'
                          AND external_id = %s AND branch_scope_id = ''
                        """,
                        (place.platform, place.external_id),
                    )
                    row = cur.fetchone()
                    if row:
                        branch_id = row["internal_entity_id"]

                if not branch_id:
                    branch_id = _deterministic_uuid("branch", f"{place.platform}:{place.external_id}")
                    restaurant_id = _deterministic_uuid("restaurant", f"{place.platform}:{place.external_id}")
                    cur.execute(
                        """
                        INSERT INTO restaurant (restaurant_id, name_original, name_en, aliases_json)
                        VALUES (%s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            name_original = VALUES(name_original),
                            name_en = COALESCE(VALUES(name_en), name_en),
                            updated_at = CURRENT_TIMESTAMP(6)
                        """,
                        (
                            restaurant_id,
                            place.name_original[:255],
                            place.name_en[:255] if place.name_en else None,
                            json.dumps(place.aliases, ensure_ascii=False) if place.aliases else None,
                        ),
                    )

                    # MySQL 8.0 POINT(x, y) constructor uses (lon, lat); validate ranges [-90,90] & [-180,180]
                    lat_f = float(place.latitude) if place.latitude is not None else None
                    lng_f = float(place.longitude) if place.longitude is not None else None
                    has_valid_coords = (
                        lat_f is not None
                        and lng_f is not None
                        and -90.0 <= lat_f <= 90.0
                        and -180.0 <= lng_f <= 180.0
                    )
                    if has_valid_coords:
                        cur.execute(
                            """
                            INSERT INTO branch (
                                branch_id, restaurant_id, name_original, name_en, aliases_json,
                                area_id, suburb, state, postcode, country, address_full, timezone,
                                latitude, longitude, coord_source, location,
                                venue_type, cuisine_tags_json, phone, website_url, google_maps_url,
                                opening_hours_json, dine_in_status, delivery_status, pickup_status,
                                price_level, business_status, workflow_state, freshness_state, observed_at
                            ) VALUES (
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, %s, 'Australia/Sydney',
                                %s, %s, %s, ST_SRID(POINT(%s, %s), 4326),
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, 'DRAFT', 'FRESH', %s
                            )
                            ON DUPLICATE KEY UPDATE
                                name_original = VALUES(name_original),
                                address_full = COALESCE(VALUES(address_full), address_full),
                                latitude = COALESCE(VALUES(latitude), latitude),
                                longitude = COALESCE(VALUES(longitude), longitude),
                                location = COALESCE(VALUES(location), location),
                                cuisine_tags_json = COALESCE(VALUES(cuisine_tags_json), cuisine_tags_json),
                                phone = COALESCE(VALUES(phone), phone),
                                website_url = COALESCE(VALUES(website_url), website_url),
                                google_maps_url = COALESCE(VALUES(google_maps_url), google_maps_url),
                                opening_hours_json = COALESCE(VALUES(opening_hours_json), opening_hours_json),
                                dine_in_status = IF(VALUES(dine_in_status) != 'UNKNOWN', VALUES(dine_in_status), dine_in_status),
                                delivery_status = IF(VALUES(delivery_status) != 'UNKNOWN', VALUES(delivery_status), delivery_status),
                                pickup_status = IF(VALUES(pickup_status) != 'UNKNOWN', VALUES(pickup_status), pickup_status),
                                price_level = COALESCE(VALUES(price_level), price_level),
                                observed_at = VALUES(observed_at),
                                updated_at = CURRENT_TIMESTAMP(6)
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
                                place.latitude,
                                place.longitude,
                                place.platform,
                                lng_f,
                                lat_f,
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
                            ),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO branch (
                                branch_id, restaurant_id, name_original, name_en, aliases_json,
                                area_id, suburb, state, postcode, country, address_full, timezone,
                                venue_type, cuisine_tags_json, phone, website_url, google_maps_url,
                                opening_hours_json, dine_in_status, delivery_status, pickup_status,
                                price_level, business_status, workflow_state, freshness_state, observed_at
                            ) VALUES (
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, %s, 'Australia/Sydney',
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, 'DRAFT', 'FRESH', %s
                            )
                            ON DUPLICATE KEY UPDATE
                                address_full = COALESCE(VALUES(address_full), address_full),
                                observed_at = VALUES(observed_at),
                                updated_at = CURRENT_TIMESTAMP(6)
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
                            ),
                        )
                else:
                    # Update delivery_status when a delivery platform matches an existing branch
                    if place.platform in ("UBER_EATS", "DOORDASH", "HUNGRYPANDA"):
                        cur.execute(
                            """
                            UPDATE branch
                            SET delivery_status = 'SUPPORTED',
                                updated_at = CURRENT_TIMESTAMP(6)
                            WHERE branch_id = %s
                            """,
                            (branch_id,),
                        )

                # 3. ExternalMapping for Branch
                mapping_id = _deterministic_uuid("ext_map_branch", f"{place.platform}:{place.external_id}")
                cur.execute(
                    """
                    INSERT INTO external_mapping (
                        mapping_id, provider, external_entity_type, external_id, branch_scope_id,
                        internal_entity_type, internal_entity_id, external_url, external_name,
                        confidence, review_status, evidence_json, source_record_id
                    ) VALUES (%s, %s, 'BRANCH', %s, '', 'BRANCH', %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        internal_entity_id = VALUES(internal_entity_id),
                        external_url = VALUES(external_url),
                        external_name = VALUES(external_name),
                        confidence = VALUES(confidence),
                        review_status = VALUES(review_status),
                        evidence_json = VALUES(evidence_json),
                        source_record_id = VALUES(source_record_id),
                        updated_at = CURRENT_TIMESTAMP(6)
                    """,
                    (
                        mapping_id,
                        place.platform,
                        place.external_id[:255],
                        branch_id,
                        place.external_url[:1024] if place.external_url else None,
                        place.name_original[:255],
                        place.match_confidence if place.match_confidence is not None else Decimal("1.000"),
                        place.match_review_status or ("VERIFIED" if place.platform == "GOOGLE_MAPS" else "AUTO_MATCHED"),
                        json.dumps(place.match_evidence, ensure_ascii=False) if place.match_evidence else None,
                        source_record_id,
                    ),
                )

                # 4. Store Rating (branch_rating)
                if place.store_rating and (
                    place.store_rating.rating_score is not None or place.store_rating.rating_count is not None
                ):
                    sr_obj = place.store_rating
                    br_sha = _sha256_json(sr_obj.model_dump(mode="json"))
                    br_id = _deterministic_uuid("branch_rating", f"{branch_id}:{place.platform}:{br_sha}")
                    cur.execute(
                        "UPDATE branch_rating SET is_current = 0 WHERE branch_id = %s AND channel = %s",
                        (branch_id, place.platform),
                    )
                    cur.execute(
                        """
                        INSERT INTO branch_rating (
                            branch_rating_id, branch_id, channel, source_id, source_record_id,
                            rating_score, rating_scale, rating_count, rating_breakdown_json,
                            price_level, delivery_fee_text, delivery_time_text,
                            is_current, content_sha256, observed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            is_current = 1,
                            source_record_id = VALUES(source_record_id),
                            observed_at = VALUES(observed_at),
                            updated_at = CURRENT_TIMESTAMP(6)
                        """,
                        (
                            br_id,
                            branch_id,
                            place.platform,
                            source_id,
                            source_record_id,
                            sr_obj.rating_score,
                            sr_obj.rating_scale,
                            sr_obj.rating_count,
                            json.dumps(sr_obj.rating_breakdown) if sr_obj.rating_breakdown else None,
                            sr_obj.price_level[:32] if sr_obj.price_level else None,
                            sr_obj.delivery_fee_text[:64] if sr_obj.delivery_fee_text else None,
                            sr_obj.delivery_time_text[:64] if sr_obj.delivery_time_text else None,
                            br_sha,
                            observed_at,
                        ),
                    )

                # 5. Menu Items, Revisions, Offers, OfferVersions, Item Ratings & Snapshot
                snapshot_entries: list[tuple[str, str, str, str, int]] = []
                for idx, item in enumerate(place.menu_items):
                    norm_key = _norm_item_key(item.name_original, item.category_name)
                    menu_item_id = _deterministic_uuid("menu_item", f"{branch_id}:{norm_key}")
                    cur.execute(
                        """
                        INSERT INTO menu_item (
                            menu_item_id, branch_id, name_original, name_en, category_name, normalized_key
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            name_original = VALUES(name_original),
                            name_en = COALESCE(VALUES(name_en), name_en),
                            category_name = COALESCE(VALUES(category_name), category_name),
                            updated_at = CURRENT_TIMESTAMP(6)
                        """,
                        (
                            menu_item_id,
                            branch_id,
                            item.name_original[:255],
                            item.name_en[:255] if item.name_en else None,
                            item.category_name[:255] if item.category_name else None,
                            norm_key,
                        ),
                    )
                    # Retrieve canonical menu_item_id in case uq_menu_item_branch_key matched an existing row
                    cur.execute(
                        "SELECT menu_item_id FROM menu_item WHERE branch_id = %s AND normalized_key = %s",
                        (branch_id, norm_key),
                    )
                    menu_item_id = cur.fetchone()["menu_item_id"]

                    # MenuItemRevision
                    rev_payload = {
                        "name_original": item.name_original,
                        "name_en": item.name_en,
                        "category_name": item.category_name,
                        "description": item.description,
                        "dietary_tags": item.dietary_tags,
                        "image_url": item.image_url,
                    }
                    rev_sha = _sha256_json(rev_payload)
                    cur.execute(
                        "SELECT menu_item_revision_id FROM menu_item_revision WHERE menu_item_id = %s AND content_sha256 = %s LIMIT 1",
                        (menu_item_id, rev_sha),
                    )
                    existing_rev = cur.fetchone()
                    if existing_rev:
                        rev_id = existing_rev["menu_item_revision_id"]
                    else:
                        cur.execute(
                            "SELECT COALESCE(MAX(revision_no), 0) + 1 AS next_rev FROM menu_item_revision WHERE menu_item_id = %s",
                            (menu_item_id,),
                        )
                        next_rev = cur.fetchone()["next_rev"]
                        rev_id = _deterministic_uuid("mir", f"{menu_item_id}:{next_rev}:{rev_sha}")
                        dietary_facts = {t: "CONFIRMED_PRESENT" for t in item.dietary_tags} if item.dietary_tags else None
                        cur.execute(
                            """
                            INSERT INTO menu_item_revision (
                                menu_item_revision_id, menu_item_id, revision_no,
                                name_original, name_en, category_name, description,
                                dietary_facts_json, image_url, source_record_id,
                                content_sha256, workflow_state, observed_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'DRAFT', %s)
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
                            ),
                        )
                    cur.execute(
                        "UPDATE menu_item SET current_revision_id = %s WHERE menu_item_id = %s",
                        (rev_id, menu_item_id),
                    )

                    # Offer (per menu_item + channel + fulfillment_type + variant_key)
                    variant_key = (item.variant_key or "REGULAR")[:128]
                    offer_id = _deterministic_uuid(
                        "offer", f"{menu_item_id}:{place.platform}:{place.fulfillment_type}:{variant_key}"
                    )
                    cur.execute(
                        """
                        INSERT INTO offer (
                            offer_id, menu_item_id, branch_id, channel, fulfillment_type,
                            variant_key, variant_label, external_item_id
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            variant_label = COALESCE(VALUES(variant_label), variant_label),
                            external_item_id = COALESCE(VALUES(external_item_id), external_item_id),
                            updated_at = CURRENT_TIMESTAMP(6)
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
                        ),
                    )
                    cur.execute(
                        """
                        SELECT offer_id FROM offer
                        WHERE menu_item_id = %s AND channel = %s AND fulfillment_type = %s AND variant_key = %s
                        """,
                        (menu_item_id, place.platform, place.fulfillment_type, variant_key),
                    )
                    offer_id = cur.fetchone()["offer_id"]

                    # OfferVersion
                    opt_groups_dump = [g.model_dump(mode="json") for g in item.option_groups]
                    ov_payload = {
                        "base_price": str(item.base_price) if item.base_price is not None else None,
                        "currency": item.currency,
                        "tax_status": item.tax_status,
                        "option_groups": opt_groups_dump,
                        "availability": item.availability,
                        "delivery_fee": str(place.delivery_fee) if place.delivery_fee is not None else None,
                        "service_fee": str(place.service_fee) if place.service_fee is not None else None,
                    }
                    ov_sha = _sha256_json(ov_payload)
                    cur.execute(
                        "SELECT offer_version_id FROM offer_version WHERE offer_id = %s AND content_sha256 = %s LIMIT 1",
                        (offer_id, ov_sha),
                    )
                    existing_ov = cur.fetchone()
                    if existing_ov:
                        ov_id = existing_ov["offer_version_id"]
                    else:
                        cur.execute(
                            "SELECT COALESCE(MAX(version_no), 0) + 1 AS next_ver FROM offer_version WHERE offer_id = %s",
                            (offer_id,),
                        )
                        next_ver = cur.fetchone()["next_ver"]
                        ov_id = _deterministic_uuid("ov", f"{offer_id}:{next_ver}:{ov_sha}")
                        cur.execute(
                            """
                            INSERT INTO offer_version (
                                offer_version_id, offer_id, version_no, base_price, currency,
                                tax_status, budget_scope, option_groups_json, availability,
                                availability_evidence_type, delivery_fee, service_fee,
                                source_record_id, workflow_state, freshness_state, observed_at, content_sha256
                            ) VALUES (
                                %s, %s, %s, %s, %s,
                                %s, 'MENU_SUBTOTAL', %s, %s,
                                %s, %s, %s,
                                %s, 'DRAFT', 'FRESH', %s, %s
                            )
                            """,
                            (
                                ov_id,
                                offer_id,
                                next_ver,
                                item.base_price,
                                item.currency[:3],
                                item.tax_status,
                                json.dumps(opt_groups_dump, ensure_ascii=False) if opt_groups_dump else None,
                                item.availability,
                                item.availability_evidence_type,
                                place.delivery_fee,
                                place.service_fee,
                                source_record_id,
                                observed_at,
                                ov_sha,
                            ),
                        )
                    cur.execute(
                        "UPDATE offer SET current_offer_version_id = %s WHERE offer_id = %s",
                        (ov_id, offer_id),
                    )

                    # Item Rating (menu_item_rating)
                    if item.rating and any(
                        getattr(item.rating, f) is not None
                        for f in ("rating_score", "thumbs_up_pct", "rating_count", "likes_count", "popularity_badge", "raw_rating_text")
                    ):
                        irat = item.rating
                        ir_sha = _sha256_json(irat.model_dump(mode="json"))
                        ir_id = _deterministic_uuid("item_rating", f"{menu_item_id}:{place.platform}:{ir_sha}")
                        cur.execute(
                            "UPDATE menu_item_rating SET is_current = 0 WHERE menu_item_id = %s AND channel = %s",
                            (menu_item_id, place.platform),
                        )
                        cur.execute(
                            """
                            INSERT INTO menu_item_rating (
                                menu_item_rating_id, menu_item_id, offer_id, branch_id, channel,
                                source_id, source_record_id, rating_score, thumbs_up_pct,
                                rating_count, likes_count, dislikes_count, popularity_badge,
                                raw_rating_text, is_current, content_sha256, observed_at
                            ) VALUES (
                                %s, %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, 1, %s, %s
                            )
                            ON DUPLICATE KEY UPDATE
                                is_current = 1,
                                offer_id = VALUES(offer_id),
                                observed_at = VALUES(observed_at),
                                updated_at = CURRENT_TIMESTAMP(6)
                            """,
                            (
                                ir_id,
                                menu_item_id,
                                offer_id,
                                branch_id,
                                place.platform,
                                source_id,
                                source_record_id,
                                irat.rating_score,
                                irat.thumbs_up_pct,
                                irat.rating_count,
                                irat.likes_count,
                                irat.dislikes_count,
                                irat.popularity_badge[:64] if irat.popularity_badge else None,
                                irat.raw_rating_text[:128] if irat.raw_rating_text else None,
                                ir_sha,
                                observed_at,
                            ),
                        )

                    snapshot_entries.append((menu_item_id, rev_id, offer_id, ov_id, idx))

                # 6. Menu Images (menu_image)
                saved_images = 0
                for img in place.menu_images:
                    if not img.content_sha256 or not img.local_rel_path:
                        continue
                    img_id = _deterministic_uuid("menu_image", f"{branch_id}:{place.platform}:{img.content_sha256}")
                    cur.execute(
                        """
                        INSERT INTO menu_image (
                            menu_image_id, branch_id, channel, source_id, source_record_id,
                            image_category, caption, source_url, local_rel_path, object_key,
                            storage_backend, content_sha256, mime_type, file_size_bytes,
                            width_px, height_px, sort_order, observed_at
                        ) VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            'filesystem', %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        ON DUPLICATE KEY UPDATE
                            caption = COALESCE(VALUES(caption), caption),
                            observed_at = VALUES(observed_at)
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
                        ),
                    )
                    saved_images += 1

                # 7. MenuSnapshot (immutable manifest per branch + channel + fulfillment)
                manifest_sha = _sha256_json(
                    {
                        "entries": [(m, r, o, v) for (m, r, o, v, _) in snapshot_entries],
                        "images": [img.content_sha256 for img in place.menu_images if img.content_sha256],
                    }
                )
                cur.execute(
                    """
                    SELECT menu_snapshot_id FROM menu_snapshot
                    WHERE branch_id = %s AND channel = %s AND fulfillment_type = %s AND manifest_sha256 = %s
                    LIMIT 1
                    """,
                    (branch_id, place.platform, place.fulfillment_type, manifest_sha),
                )
                existing_ms = cur.fetchone()
                if not existing_ms:
                    cur.execute(
                        """
                        UPDATE menu_snapshot SET is_current = 0
                        WHERE branch_id = %s AND channel = %s AND fulfillment_type = %s
                        """,
                        (branch_id, place.platform, place.fulfillment_type),
                    )
                    cur.execute(
                        """
                        SELECT COALESCE(MAX(snapshot_version), 0) + 1 AS next_sv
                        FROM menu_snapshot
                        WHERE branch_id = %s AND channel = %s AND fulfillment_type = %s
                        """,
                        (branch_id, place.platform, place.fulfillment_type),
                    )
                    next_sv = cur.fetchone()["next_sv"]
                    ms_id = _deterministic_uuid(
                        "ms", f"{branch_id}:{place.platform}:{place.fulfillment_type}:{next_sv}:{manifest_sha}"
                    )
                    cur.execute(
                        """
                        INSERT INTO menu_snapshot (
                            menu_snapshot_id, branch_id, channel, fulfillment_type, snapshot_version,
                            is_current, source_record_id, workflow_state, freshness_state,
                            observed_at, item_count, has_structured_menu, menu_image_count, manifest_sha256
                        ) VALUES (%s, %s, %s, %s, %s, 1, %s, 'DRAFT', 'FRESH', %s, %s, %s, %s, %s)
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
                        ),
                    )
                    seen_offers: set[str] = set()
                    for m_id, r_id, o_id, v_id, sort_idx in snapshot_entries:
                        if o_id in seen_offers:
                            continue
                        seen_offers.add(o_id)
                        se_id = _deterministic_uuid("mse", f"{ms_id}:{o_id}")
                        cur.execute(
                            """
                            INSERT INTO menu_snapshot_entry (
                                snapshot_entry_id, menu_snapshot_id, menu_item_id,
                                menu_item_revision_id, offer_id, offer_version_id, sort_order
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                            """,
                            (se_id, ms_id, m_id, r_id, o_id, v_id, sort_idx),
                        )

                # 8. Merchant Reviews (merchant_review)
                saved_reviews = 0
                for rev in place.reviews:
                    rev_sha = _sha256_json(
                        {
                            "author": rev.author_name,
                            "rating": str(rev.rating_score) if rev.rating_score is not None else None,
                            "text": (rev.review_text or "")[:500],
                            "rel": rev.published_relative,
                        }
                    )
                    ext_rev_id = (rev.external_review_id or rev_sha[:32])[:255]
                    review_id = _deterministic_uuid("review", f"{source_id}:{branch_id}:{ext_rev_id}")
                    cur.execute(
                        """
                        INSERT INTO merchant_review (
                            review_id, branch_id, channel, source_id, source_record_id,
                            external_review_id, author_name, author_profile_url, rating_score,
                            review_text, language, published_at, published_relative,
                            likes_count, owner_reply_text, owner_reply_at,
                            mentioned_dishes_json, photo_urls_json, content_sha256, observed_at
                        ) VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        ON DUPLICATE KEY UPDATE
                            review_text = COALESCE(VALUES(review_text), review_text),
                            likes_count = COALESCE(VALUES(likes_count), likes_count),
                            owner_reply_text = COALESCE(VALUES(owner_reply_text), owner_reply_text),
                            observed_at = VALUES(observed_at)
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
                            rev.rating_score,
                            rev.review_text,
                            rev.language[:16] if rev.language else None,
                            _to_naive_utc(rev.published_at),
                            rev.published_relative[:64] if rev.published_relative else None,
                            rev.likes_count,
                            rev.owner_reply_text,
                            _to_naive_utc(rev.owner_reply_at),
                            json.dumps(rev.mentioned_dishes, ensure_ascii=False) if rev.mentioned_dishes else None,
                            json.dumps(rev.photo_urls, ensure_ascii=False) if rev.photo_urls else None,
                            rev_sha,
                            observed_at,
                        ),
                    )
                    saved_reviews += 1

                # Bump catalog_revision
                cur.execute("UPDATE catalog_state SET catalog_revision = catalog_revision + 1 WHERE state_id = 1")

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
        now = _to_naive_utc(datetime.now(timezone.utc))
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scrape_checkpoint (
                        checkpoint_id, platform, target_key, branch_id, target_name, target_url,
                        status, items_count, reviews_count, images_count,
                        error_code, error_message, attempts, last_run_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s)
                    ON DUPLICATE KEY UPDATE
                        branch_id = COALESCE(VALUES(branch_id), branch_id),
                        target_name = COALESCE(VALUES(target_name), target_name),
                        target_url = COALESCE(VALUES(target_url), target_url),
                        status = VALUES(status),
                        items_count = VALUES(items_count),
                        reviews_count = VALUES(reviews_count),
                        images_count = VALUES(images_count),
                        error_code = VALUES(error_code),
                        error_message = VALUES(error_message),
                        attempts = attempts + 1,
                        last_run_at = VALUES(last_run_at),
                        updated_at = CURRENT_TIMESTAMP(6)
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
                    ),
                )

    def get_summary_counts(self) -> dict[str, Any]:
        with self.connection() as conn:
            with conn.cursor() as cur:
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
                counts = {}
                for t in tables:
                    cur.execute(f"SELECT COUNT(*) AS cnt FROM {t}")
                    counts[t] = cur.fetchone()["cnt"]
                cur.execute(
                    """
                    SELECT channel, COUNT(DISTINCT branch_id) AS branches, COUNT(*) AS offers
                    FROM offer GROUP BY channel
                    """
                )
                counts["offers_by_channel"] = cur.fetchall()
                cur.execute(
                    """
                    SELECT channel, COUNT(*) AS reviews
                    FROM merchant_review GROUP BY channel
                    """
                )
                counts["reviews_by_channel"] = cur.fetchall()
                cur.execute(
                    """
                    SELECT channel, COUNT(*) AS images
                    FROM menu_image GROUP BY channel
                    """
                )
                counts["images_by_channel"] = cur.fetchall()
                return counts

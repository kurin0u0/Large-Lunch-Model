from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = REPO_ROOT / "services" / "business-api" / "src" / "main" / "resources" / "db" / "migration"

# Load .env.local first, then .env (without overriding already-set OS env vars)
for env_name in (".env.local", ".env"):
    env_path = REPO_ROOT / env_name
    if env_path.exists():
        load_dotenv(env_path, override=False)


@dataclass(frozen=True)
class DBConfig:
    host: str = os.getenv("DB_HOST", "127.0.0.1")
    port: int = int(os.getenv("DB_PORT", "3306"))
    database: str = os.getenv("DB_NAME", "large_lunch_local")
    user: str = os.getenv("DB_APP_USER", "root")
    password: str = os.getenv("DB_APP_PASSWORD", "")
    migration_user: str = os.getenv("DB_MIGRATION_USER", os.getenv("DB_APP_USER", "root"))
    migration_password: str = os.getenv("DB_MIGRATION_PASSWORD", os.getenv("DB_APP_PASSWORD", ""))


@dataclass(frozen=True)
class ScraperConfig:
    headless: bool = os.getenv("SCRAPER_HEADLESS", "true").lower() not in ("0", "false", "no")
    max_reviews_per_platform: int = int(os.getenv("SCRAPER_MAX_REVIEWS_PER_PLATFORM", "30"))
    min_delay_seconds: float = float(os.getenv("SCRAPER_MIN_DELAY_SECONDS", "1.5"))
    max_delay_seconds: float = float(os.getenv("SCRAPER_MAX_DELAY_SECONDS", "3.5"))
    suburb: str = os.getenv("SCRAPER_SUBURB", "Kingsford")
    state: str = os.getenv("SCRAPER_STATE", "NSW")
    postcode: str = os.getenv("SCRAPER_POSTCODE", "2032")
    extra_postcodes: tuple[str, ...] = ()
    country: str = os.getenv("SCRAPER_COUNTRY", "Australia")
    area_id: str = "sydney_kingsford"
    timezone: str = "Australia/Sydney"
    delivery_seed_address: str = "450 Anzac Parade, Kingsford NSW 2032"
    # Kingsford NSW 2032 center & generous bounding box
    center_lat: float = -33.9226
    center_lng: float = 151.2269
    bbox_min_lat: float = -33.9380
    bbox_max_lat: float = -33.9120
    bbox_min_lng: float = 151.2130
    bbox_max_lng: float = 151.2400
    core_min_lat: float = -33.9315
    core_max_lat: float = -33.9160
    core_min_lng: float = 151.2195
    core_max_lng: float = 151.2345
    gmaps_folder: str = "google_maps"
    ubereats_folder: str = "uber_eats"
    raw_data_root: Path = (REPO_ROOT / os.getenv("RAW_DATA_ROOT", "data/raw")).resolve()
    processed_data_root: Path = (REPO_ROOT / os.getenv("PROCESSED_DATA_ROOT", "data/processed")).resolve()


SUBURB_PRESETS: dict[str, dict[str, object]] = {
    "kingsford": {
        "suburb": "Kingsford",
        "state": "NSW",
        "postcode": "2032",
        "extra_postcodes": (),
        "area_id": "sydney_kingsford",
        "delivery_seed_address": "450 Anzac Parade, Kingsford NSW 2032",
        "center_lat": -33.9226,
        "center_lng": 151.2269,
        "bbox_min_lat": -33.9380,
        "bbox_max_lat": -33.9120,
        "bbox_min_lng": 151.2130,
        "bbox_max_lng": 151.2400,
        "core_min_lat": -33.9315,
        "core_max_lat": -33.9160,
        "core_min_lng": 151.2195,
        "core_max_lng": 151.2345,
        "gmaps_folder": "google_maps",
        "ubereats_folder": "uber_eats",
    },
    "kensington": {
        "suburb": "Kensington",
        "state": "NSW",
        "postcode": "2033",
        "extra_postcodes": ("2052",),  # UNSW Sydney Kensington campus postcode
        "area_id": "sydney_kensington",
        "delivery_seed_address": "180 Anzac Parade, Kensington NSW 2033",
        "center_lat": -33.9135,
        "center_lng": 151.2245,
        "bbox_min_lat": -33.9240,
        "bbox_max_lat": -33.8980,
        "bbox_min_lng": 151.2100,
        "bbox_max_lng": 151.2390,
        "core_min_lat": -33.9200,
        "core_max_lat": -33.9020,
        "core_min_lng": 151.2150,
        "core_max_lng": 151.2345,
        "gmaps_folder": "google_maps_kensington",
        "ubereats_folder": "uber_eats_kensington",
    },
}


SOURCE_DEFINITIONS = {
    "GOOGLE_MAPS": {
        "source_id": "src_google_maps_kingsford",
        "source_type": "PUBLIC_WEB_SCRAPE",
        "provider": "GOOGLE_MAPS",
        "terms_url": "https://developers.google.com/maps/documentation/places/web-service/policies",
        "fetch_allowed": "ALLOWED",
        "storage_allowed": "ALLOWED",
        "display_allowed": "UNKNOWN",
        "llm_processing_allowed": "UNKNOWN",
        "retention_policy": "local_dev_pilot_review_required",
        "attribution_rules": "Google Maps attribution required; review ToS before production redistribution",
        "redistribution_allowed": 0,
        "refresh_policy": "manual_or_7d",
    },
    "UBER_EATS": {
        "source_id": "src_uber_eats_kingsford",
        "source_type": "PUBLIC_WEB_SCRAPE",
        "provider": "UBER_EATS",
        "terms_url": "https://developer.uber.com/docs/eats/guides/authentication",
        "fetch_allowed": "ALLOWED",
        "storage_allowed": "ALLOWED",
        "display_allowed": "UNKNOWN",
        "llm_processing_allowed": "UNKNOWN",
        "retention_policy": "local_dev_pilot_24h_freshness",
        "attribution_rules": "Uber Eats channel offer; verify partner authorization before production",
        "redistribution_allowed": 0,
        "refresh_policy": "24h",
    },
    "DOORDASH": {
        "source_id": "src_doordash_kingsford",
        "source_type": "PUBLIC_WEB_SCRAPE",
        "provider": "DOORDASH",
        "terms_url": "https://developer.doordash.com/en-US/docs/marketplace/overview/getting_started/setting_up_account/",
        "fetch_allowed": "ALLOWED",
        "storage_allowed": "ALLOWED",
        "display_allowed": "UNKNOWN",
        "llm_processing_allowed": "UNKNOWN",
        "retention_policy": "local_dev_pilot_24h_freshness",
        "attribution_rules": "DoorDash channel offer; verify partner authorization before production",
        "redistribution_allowed": 0,
        "refresh_policy": "24h",
    },
    "HUNGRYPANDA": {
        "source_id": "src_hungrypanda_kingsford",
        "source_type": "PUBLIC_WEB_SCRAPE",
        "provider": "HUNGRYPANDA",
        "terms_url": "https://www.hungrypanda.co/merchants/",
        "fetch_allowed": "ALLOWED",
        "storage_allowed": "ALLOWED",
        "display_allowed": "UNKNOWN",
        "llm_processing_allowed": "UNKNOWN",
        "retention_policy": "local_dev_pilot_24h_freshness",
        "attribution_rules": "HungryPanda channel offer; verify partner authorization before production",
        "redistribution_allowed": 0,
        "refresh_policy": "24h",
    },
}


def get_db_config() -> DBConfig:
    # Re-load .env.local in case user updated it after import
    env_path = REPO_ROOT / ".env.local"
    if env_path.exists():
        load_dotenv(env_path, override=True)
    return DBConfig(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "large_lunch_local"),
        user=os.getenv("DB_APP_USER", "root"),
        password=os.getenv("DB_APP_PASSWORD", ""),
        migration_user=os.getenv("DB_MIGRATION_USER", os.getenv("DB_APP_USER", "root")),
        migration_password=os.getenv("DB_MIGRATION_PASSWORD", os.getenv("DB_APP_PASSWORD", "")),
    )


def get_scraper_config(suburb_key: str | None = None) -> ScraperConfig:
    if not suburb_key:
        return ScraperConfig()
    key = suburb_key.strip().lower()
    if key not in SUBURB_PRESETS:
        raise ValueError(f"Unknown suburb preset '{suburb_key}'. Supported: {sorted(SUBURB_PRESETS)}")
    return ScraperConfig(**SUBURB_PRESETS[key])

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .config import REPO_ROOT, get_db_config, get_scraper_config
from .db import CatalogDatabase
from .matcher import match_store_to_branch
from .models import ScrapedPlace
from .scrapers.common import launch_interactive_login_browser
from .scrapers.doordash import scrape_doordash_kingsford
from .scrapers.google_maps import discover_kingsford_places, scrape_all_kingsford_google_maps
from .scrapers.hungrypanda import check_hungrypanda_web_status, import_hungrypanda_json
from .scrapers.ubereats import scrape_ubereats_kingsford
from .sqlite_db import DEFAULT_MYSQL_EXPORT_PATH, DEFAULT_SQLITE_PATH, LocalSQLiteDatabase

DEFAULT_PROFILE_DIR = REPO_ROOT / "data" / "raw" / ".browser_profile"
DEFAULT_LOGIN_SENTINEL = REPO_ROOT / "data" / "raw" / ".login_done"


def _cmd_migrate(backend: str, sqlite_path: Path | None = None) -> int:
    if backend == "sqlite":
        db = LocalSQLiteDatabase(sqlite_path or DEFAULT_SQLITE_PATH)
        applied = db.run_migrations()
        print(f"Local SQLite ready: {db.db_path} ({applied})")
        return 0
    db = CatalogDatabase(get_db_config())
    info = db.test_connection()
    print(f"Connected to MySQL {info.get('version')} (charset={info.get('charset')})")
    applied = db.run_migrations()
    print("Migrations applied:", applied or "(already up to date)")
    return 0


def _cmd_sync_db(
    backend: str = "sqlite",
    platforms: list[str] | None = None,
    sqlite_path: Path | None = None,
    export_sql: bool = True,
) -> int:
    cfg = get_scraper_config()
    db: LocalSQLiteDatabase | CatalogDatabase = (
        LocalSQLiteDatabase(sqlite_path or DEFAULT_SQLITE_PATH)
        if backend == "sqlite"
        else CatalogDatabase(get_db_config())
    )
    db.run_migrations()

    ordered_platforms = platforms or [
        "google_maps",
        "google_maps_kensington",
        "uber_eats",
        "uber_eats_kensington",
        "doordash",
        "hungrypanda",
    ]
    totals = {"places": 0, "items": 0, "reviews": 0, "images": 0, "unresolved_skipped": 0}

    for folder in ordered_platforms:
        places_dir = cfg.processed_data_root / folder / "places"
        if not places_dir.exists():
            continue
        files = sorted(places_dir.glob("*.json"))
        if not files:
            continue
        is_gmaps = folder.startswith("google_maps")
        canonical_branches = db.get_canonical_branches() if not is_gmaps else []
        print(f"[sync-db:{backend}] Loading {len(files)} files from {folder}...", flush=True)
        for fp in files:
            place = ScrapedPlace.model_validate_json(fp.read_text(encoding="utf-8"))
            target_branch_id = None
            if place.platform != "GOOGLE_MAPS":
                mr = match_store_to_branch(
                    place.name_original,
                    place.address_full,
                    float(place.latitude) if place.latitude is not None else None,
                    float(place.longitude) if place.longitude is not None else None,
                    canonical_branches,
                )
                if mr.branch_id:
                    target_branch_id = mr.branch_id
                    place.matched_branch_id = mr.branch_id
                    place.match_confidence = mr.confidence
                    place.match_review_status = mr.review_status
                    place.match_evidence = mr.evidence
                else:
                    totals["unresolved_skipped"] += 1
                    continue

            res = db.upsert_place(place, target_branch_id=target_branch_id)
            db.record_checkpoint(
                platform=place.platform,
                target_key=place.external_id,
                status="COMPLETED",
                branch_id=res["branch_id"],
                target_name=place.name_original,
                target_url=place.external_url,
                items_count=res["items"],
                reviews_count=res["reviews"],
                images_count=res["images"],
            )
            totals["places"] += 1
            totals["items"] += res["items"]
            totals["reviews"] += res["reviews"]
            totals["images"] += res["images"]

    print("\n=== SYNC TOTALS ===")
    print(json.dumps(totals, indent=2))
    print("\n=== DATABASE SUMMARY ===")
    print(json.dumps(db.get_summary_counts(), indent=2, default=str))

    if backend == "sqlite" and export_sql and isinstance(db, LocalSQLiteDatabase):
        sql_path = db.export_mysql_sql(DEFAULT_MYSQL_EXPORT_PATH)
        print(f"\nExported MySQL-compatible SQL dump: {sql_path}")
    return 0


def _cmd_status(sqlite_path: Path | None = None) -> int:
    cfg = get_scraper_config()
    summary = {"processed_files": {}, "raw_images": {}}
    for folder in ("google_maps", "uber_eats", "doordash", "hungrypanda"):
        pdir = cfg.processed_data_root / folder / "places"
        summary["processed_files"][folder] = len(list(pdir.glob("*.json"))) if pdir.exists() else 0
        rdir = cfg.raw_data_root / folder
        summary["raw_images"][folder] = sum(1 for _ in rdir.rglob("*") if _.is_file()) if rdir.exists() else 0
    disc = cfg.processed_data_root / "google_maps" / "discovered_places.json"
    excl = cfg.processed_data_root / "google_maps" / "excluded_discovery.json"
    summary["gmaps_discovered_candidates"] = len(json.loads(disc.read_text(encoding="utf-8"))) if disc.exists() else 0
    summary["gmaps_excluded_discovery"] = len(json.loads(excl.read_text(encoding="utf-8"))) if excl.exists() else 0
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    sp = sqlite_path or DEFAULT_SQLITE_PATH
    if sp.exists():
        print("\n=== LOCAL SQLITE COUNTS ===")
        sdb = LocalSQLiteDatabase(sp)
        print(json.dumps(sdb.get_summary_counts(), indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Large-Lunch-Model Kingsford Data Ingestion CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_mig = sub.add_parser("migrate", help="Initialize local SQLite (default) or MySQL schema")
    p_mig.add_argument("--backend", choices=["sqlite", "mysql"], default="sqlite")
    p_mig.add_argument("--sqlite-path", type=Path, default=None)

    p_st = sub.add_parser("status", help="Show local processed data & SQLite counts")
    p_st.add_argument("--sqlite-path", type=Path, default=None)

    p_login = sub.add_parser("open-login-browser", help="Open visible Chrome with persistent profile for login/verification")
    p_login.add_argument("--profile-dir", type=Path, default=DEFAULT_PROFILE_DIR)
    p_login.add_argument("--sentinel-file", type=Path, default=DEFAULT_LOGIN_SENTINEL)

    p_disc = sub.add_parser("discover-gmaps", help="Discover all meal restaurants in target suburb on Google Maps")
    p_disc.add_argument("--suburb", default="kingsford")
    p_disc.add_argument("--headed", action="store_true")
    p_disc.add_argument("--profile-dir", type=Path, default=None)

    p_gm = sub.add_parser("scrape-gmaps", help="Scrape Google Maps details, menus/images, ratings & reviews")
    p_gm.add_argument("--suburb", default="kingsford")
    p_gm.add_argument("--headed", action="store_true")
    p_gm.add_argument("--profile-dir", type=Path, default=None)
    p_gm.add_argument("--login-wait", action="store_true")
    p_gm.add_argument("--limit", type=int, default=None)
    p_gm.add_argument("--no-resume", action="store_true")

    p_ue = sub.add_parser("scrape-ubereats", help="Scrape Uber Eats AU for matched restaurants in target suburb")
    p_ue.add_argument("--suburb", default="kingsford")
    p_ue.add_argument("--headed", action="store_true")
    p_ue.add_argument("--profile-dir", type=Path, default=None)
    p_ue.add_argument("--login-wait", action="store_true")
    p_ue.add_argument("--limit", type=int, default=None)
    p_ue.add_argument("--no-resume", action="store_true")

    p_dd = sub.add_parser("scrape-doordash", help="Scrape DoorDash AU for matched Kingsford restaurants")
    p_dd.add_argument("--headed", action="store_true")
    p_dd.add_argument("--profile-dir", type=Path, default=None)
    p_dd.add_argument("--login-wait", action="store_true")
    p_dd.add_argument("--limit", type=int, default=None)
    p_dd.add_argument("--no-resume", action="store_true")

    p_hp = sub.add_parser("scrape-hungrypanda", help="Check HungryPanda web status or import JSON")
    p_hp.add_argument("--input-json", type=Path, default=None)

    p_sync = sub.add_parser("sync-db", help="Write all scraped data into local SQLite (default) or MySQL")
    p_sync.add_argument("--backend", choices=["sqlite", "mysql"], default="sqlite")
    p_sync.add_argument("--sqlite-path", type=Path, default=None)
    p_sync.add_argument("--platforms", nargs="*", default=None)
    p_sync.add_argument("--no-export-sql", action="store_true")

    args = parser.parse_args(argv)
    cfg = get_scraper_config(getattr(args, "suburb", None))

    if args.command == "migrate":
        return _cmd_migrate(args.backend, args.sqlite_path)
    if args.command == "status":
        return _cmd_status(args.sqlite_path)
    if args.command == "open-login-browser":
        res = asyncio.run(launch_interactive_login_browser(args.profile_dir, args.sentinel_file))
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "discover-gmaps":
        res = asyncio.run(
            discover_kingsford_places(cfg, headless=not args.headed, user_data_dir=args.profile_dir)
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "scrape-gmaps":
        res = asyncio.run(
            scrape_all_kingsford_google_maps(
                cfg,
                headless=not args.headed,
                user_data_dir=args.profile_dir,
                limit=args.limit,
                resume=not args.no_resume,
                interactive_login_wait=args.login_wait,
            )
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "scrape-ubereats":
        res = asyncio.run(
            scrape_ubereats_kingsford(
                cfg,
                headless=not args.headed,
                user_data_dir=args.profile_dir,
                limit=args.limit,
                resume=not args.no_resume,
                interactive_login_wait=args.login_wait,
            )
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "scrape-doordash":
        res = asyncio.run(
            scrape_doordash_kingsford(
                cfg,
                headless=not args.headed,
                user_data_dir=args.profile_dir,
                limit=args.limit,
                resume=not args.no_resume,
                interactive_login_wait=args.login_wait,
            )
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "scrape-hungrypanda":
        if args.input_json:
            res = import_hungrypanda_json(args.input_json, cfg)
        else:
            res = check_hungrypanda_web_status()
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.command == "sync-db":
        return _cmd_sync_db(
            backend=args.backend,
            platforms=args.platforms,
            sqlite_path=args.sqlite_path,
            export_sql=not args.no_export_sql,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

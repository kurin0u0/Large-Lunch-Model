#!/usr/bin/env python3
"""Testable manifest and precondition verifier for scripts/backup/restore-drill.sh (astra-R5-P2-8).

Enforces:
  - `--expected-source-db` ALWAYS requires a readable manifest with a valid, matching `database`
    identifier string; neither `--allow-legacy-no-meta` nor `--allow-legacy-manifest` (v1) may bypass it.
  - `--require-consistent-snapshot` ALWAYS requires a readable manifest whose
    `catalog_snapshot_consistent` is strictly JSON boolean `true` (never defaults to true when absent
    and never converts strings via `bool()`).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ARCHIVE_RE = re.compile(r"^[A-Za-z0-9._-]+\.sql\.gz\.(age|cms)$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SHA256_LOWER_RE = re.compile(r"^[0-9a-f]{64}$")
DB_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")


class RestoreManifestError(RuntimeError):
    """Raised when restore-drill manifest preconditions or content verification fail."""


def _is_strict_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate_restore_preconditions(
    *,
    has_meta: bool,
    expected_source_db: str = "",
    require_consistent_snapshot: bool = False,
    allow_legacy_no_meta: bool = False,
    direct_mode: bool = False,
) -> None:
    if expected_source_db and not DB_IDENT_RE.fullmatch(expected_source_db):
        raise RestoreManifestError(f"Invalid --expected-source-db: {expected_source_db}")
    if require_consistent_snapshot and not has_meta:
        raise RestoreManifestError(
            "--require-consistent-snapshot cannot be satisfied without a readable manifest."
        )
    if expected_source_db and not has_meta:
        raise RestoreManifestError(
            "--expected-source-db requires a readable manifest with a valid 'database' field "
            "(cannot be relaxed by --allow-legacy-no-meta)."
        )
    if not direct_mode and not has_meta and not allow_legacy_no_meta:
        raise RestoreManifestError(
            "Missing required backup manifest (pass --allow-legacy-no-meta only for legacy archives)."
        )


def verify_restore_manifest(
    meta_path: Path,
    *,
    actual_sha: str,
    base_name: str,
    flyway_ver: str,
    table_count: int,
    catalog_rev: int,
    venues: int,
    offers: int,
    policies: int,
    policy_digest: str,
    require_consistent_snapshot: bool,
    allow_legacy_manifest: bool,
    direct_mode: bool,
    target_db_name: str,
    expected_source_db: str,
    active_rel_is_null: bool,
    actual_active_rel_raw: str = "",
    active_rel_row: str = "",
) -> tuple[bool, int, str]:
    actual_active_rel = None if active_rel_is_null else actual_active_rel_raw
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RestoreManifestError(f"Unreadable or invalid JSON manifest '{meta_path}': {exc}") from None
    if not isinstance(meta, dict):
        raise RestoreManifestError("Manifest root must be a JSON object")

    # Always validate archive and sha256 types & strict formats even in direct mode (astra-R4-P2-9).
    meta_archive = meta.get("archive")
    if not isinstance(meta_archive, str) or not ARCHIVE_RE.fullmatch(meta_archive):
        raise RestoreManifestError(
            f"Manifest archive must be a valid encrypted backup filename (got {meta_archive!r})"
        )
    meta_sha = meta.get("sha256")
    if not isinstance(meta_sha, str) or not SHA256_RE.fullmatch(meta_sha):
        raise RestoreManifestError(f"Manifest sha256 must be a 64-char hex digest (got {meta_sha!r})")

    if not direct_mode:
        if meta_archive != base_name:
            raise RestoreManifestError(f"Manifest archive mismatch: {meta_archive} != {base_name}")
        if meta_sha.lower() != actual_sha.lower():
            raise RestoreManifestError("Manifest sha256 mismatch")

    if meta.get("empty_db_mode") is True:
        raise RestoreManifestError(
            "Backup manifest indicates empty_db_mode=true; cannot verify migrated database restore."
        )

    mver = meta.get("manifest_version")
    if mver is None:
        if not allow_legacy_manifest:
            raise RestoreManifestError(
                "Manifest is missing required 'manifest_version' (pass --allow-legacy-manifest only for legacy v1 archives)."
            )
        manifest_ver = 1
    elif _is_strict_int(mver) and mver == 2:
        manifest_ver = 2
    else:
        raise RestoreManifestError(f"Unsupported manifest_version: {mver!r} (expected 2).")

    # Validate manifest database type, format, and expected identity (astra-R4-P2-10, astra-R5-P2-8).
    # When --expected-source-db is explicitly specified, legacy v1 manifests MUST also provide a valid matching `database`.
    if manifest_ver == 2 or expected_source_db or "database" in meta:
        meta_db = meta.get("database")
        if not isinstance(meta_db, str) or not DB_IDENT_RE.fullmatch(meta_db):
            raise RestoreManifestError(
                f"Manifest database must be a valid MySQL schema identifier string (got {meta_db!r})"
            )
        if direct_mode and meta_db != target_db_name:
            raise RestoreManifestError(
                f"Manifest database mismatch in direct mode (manifest={meta_db!r}, target={target_db_name!r})"
            )
        if expected_source_db and meta_db != expected_source_db:
            raise RestoreManifestError(
                f"Manifest database mismatch against --expected-source-db (manifest={meta_db!r}, expected={expected_source_db!r})"
            )

    if manifest_ver == 2:
        required_v2 = (
            "manifest_version",
            "archive",
            "sha256",
            "database",
            "empty_db_mode",
            "flyway_version",
            "tables",
            "catalog_snapshot_consistent",
            "active_release_id",
            "catalog_revision",
            "active_release",
            "source_policy_digest",
            "stable_counts",
            "observed_counts",
        )
        missing_fields = [k for k in required_v2 if k not in meta]
        if missing_fields:
            raise RestoreManifestError(f"Manifest v2 missing required field(s): {missing_fields}")
        if meta["empty_db_mode"] is not False:
            raise RestoreManifestError(
                f"Manifest v2 empty_db_mode must be boolean false for migrated backups (got {meta['empty_db_mode']!r})"
            )
        if not isinstance(meta["catalog_snapshot_consistent"], bool):
            raise RestoreManifestError("Manifest v2 catalog_snapshot_consistent must be a boolean")
        if not isinstance(meta["flyway_version"], str) or not meta["flyway_version"].isdigit():
            raise RestoreManifestError("Manifest v2 flyway_version must be a numeric string")
        if not _is_strict_int(meta["tables"]) or meta["tables"] <= 0:
            raise RestoreManifestError("Manifest v2 tables must be a positive integer")
        if not _is_strict_int(meta["catalog_revision"]):
            raise RestoreManifestError("Manifest v2 catalog_revision must be an integer")
        if not isinstance(meta["source_policy_digest"], str) or not SHA256_LOWER_RE.fullmatch(meta["source_policy_digest"]):
            raise RestoreManifestError(
                "Manifest v2 source_policy_digest must be a 64-char lowercase hex SHA-256 digest"
            )

        ar_id = meta["active_release_id"]
        ar_obj = meta["active_release"]
        if ar_id is None:
            if ar_obj is not None:
                raise RestoreManifestError("Manifest v2 active_release must be null when active_release_id is null")
        elif isinstance(ar_id, str) and ar_id != "":
            if not isinstance(ar_obj, dict):
                raise RestoreManifestError(
                    "Manifest v2 active_release must be an object when active_release_id is non-null"
                )
            for k in ("release_id", "status", "snapshot_hash", "manifest_hash"):
                if k not in ar_obj or not isinstance(ar_obj[k], str):
                    raise RestoreManifestError(f"Manifest v2 active_release.{k} missing or not a string")
            for k in ("expected_restaurants", "expected_offers", "venue_count", "offer_count"):
                if k not in ar_obj or not _is_strict_int(ar_obj[k]):
                    raise RestoreManifestError(f"Manifest v2 active_release.{k} missing or not an integer")
            if ar_obj["release_id"] != ar_id:
                raise RestoreManifestError("Manifest v2 active_release.release_id does not match active_release_id")
        else:
            raise RestoreManifestError(
                f"Manifest v2 active_release_id must be null or non-empty string (got {ar_id!r})"
            )

        if not isinstance(meta["stable_counts"], dict):
            raise RestoreManifestError("Manifest v2 stable_counts must be an object")
        for k in ("catalog_venue", "catalog_offer", "source_policy"):
            if k not in meta["stable_counts"] or not _is_strict_int(meta["stable_counts"][k]):
                raise RestoreManifestError(f"Manifest v2 stable_counts.{k} missing or not an integer")

        if not isinstance(meta["observed_counts"], dict):
            raise RestoreManifestError("Manifest v2 observed_counts must be an object")
        for k in ("users", "auth_session", "ai_request"):
            if k not in meta["observed_counts"] or not _is_strict_int(meta["observed_counts"][k]):
                raise RestoreManifestError(f"Manifest v2 observed_counts.{k} missing or not an integer")

    # Flyway version and table count are always protected by db-ops.lock against DDL.
    if str(meta.get("flyway_version")) != str(flyway_ver):
        raise RestoreManifestError(
            f"Flyway version mismatch (manifest={meta.get('flyway_version')}, restored={flyway_ver})"
        )
    if not _is_strict_int(meta.get("tables")) and not (isinstance(meta.get("tables"), str) and meta["tables"].isdigit()):
        raise RestoreManifestError(f"Manifest tables field invalid: {meta.get('tables')!r}")
    if int(meta["tables"]) != int(table_count):
        raise RestoreManifestError(f"Table count mismatch (manifest={meta['tables']}, restored={table_count})")

    # Strict JSON boolean check for catalog_snapshot_consistent (astra-R5-P2-8):
    # NEVER default missing v1 field to True and NEVER coerce strings via bool().
    raw_consistent = meta.get("catalog_snapshot_consistent")
    if manifest_ver == 2:
        consistent = raw_consistent is True
    else:
        if isinstance(raw_consistent, bool):
            consistent = raw_consistent
        else:
            if require_consistent_snapshot:
                raise RestoreManifestError(
                    "Manifest must set JSON boolean catalog_snapshot_consistent=true when "
                    f"--require-consistent-snapshot is enabled (got {raw_consistent!r})."
                )
            consistent = False

    if not consistent:
        if require_consistent_snapshot:
            raise RestoreManifestError(
                "Manifest reports catalog_snapshot_consistent=false and --require-consistent-snapshot was set."
            )
        if direct_mode:
            level = "db_only_legacy_manifest" if manifest_ver == 1 else "db_only_inconsistent_snapshot"
        else:
            level = "degraded_legacy_manifest" if manifest_ver == 1 else "degraded_inconsistent_snapshot"
        return (False, manifest_ver, level)

    stable = meta.get("stable_counts") or meta.get("counts") or {}
    expected_active_rel = meta.get("active_release_id")
    if manifest_ver == 1 and expected_active_rel == "NONE":
        expected_active_rel = None

    expected: dict = {
        "active_release_id": expected_active_rel,
        "catalog_revision": int(meta["catalog_revision"]),
        "catalog_venue": int(stable["catalog_venue"]),
        "catalog_offer": int(stable["catalog_offer"]),
        "source_policy": int(stable["source_policy"]),
    }
    actual: dict = {
        "active_release_id": actual_active_rel,
        "catalog_revision": int(catalog_rev),
        "catalog_venue": int(venues),
        "catalog_offer": int(offers),
        "source_policy": int(policies),
    }
    if manifest_ver == 2 or "source_policy_digest" in meta:
        expected["source_policy_digest"] = str(meta["source_policy_digest"])
        actual["source_policy_digest"] = policy_digest

    if manifest_ver == 2:
        expected["active_release"] = meta["active_release"]
        if actual_active_rel is None:
            actual["active_release"] = None
        else:
            rparts = active_rel_row.rstrip("\r\n").split("\t")
            if len(rparts) != 7:
                raise RestoreManifestError("Missing active_release details in restored DB")
            actual["active_release"] = {
                "release_id": actual_active_rel,
                "status": rparts[0],
                "snapshot_hash": rparts[1],
                "manifest_hash": rparts[2],
                "expected_restaurants": int(rparts[3]),
                "expected_offers": int(rparts[4]),
                "venue_count": int(rparts[5]),
                "offer_count": int(rparts[6]),
            }
    elif meta.get("active_release") is not None:
        rparts = active_rel_row.rstrip("\r\n").split("\t")
        if len(rparts) != 7:
            raise RestoreManifestError("Missing active_release details in restored DB")
        expected["active_release"] = meta["active_release"]
        actual["active_release"] = {
            "release_id": actual_active_rel,
            "status": rparts[0],
            "snapshot_hash": rparts[1],
            "manifest_hash": rparts[2],
            "expected_restaurants": int(rparts[3]),
            "expected_offers": int(rparts[4]),
            "venue_count": int(rparts[5]),
            "offer_count": int(rparts[6]),
        }

    mismatches = {k: (expected[k], actual[k]) for k in expected if expected[k] != actual[k]}
    if mismatches:
        raise RestoreManifestError(f"Restored DB state does not match backup manifest: {mismatches}")

    if direct_mode:
        level = "db_only" if manifest_ver == 2 else "db_only_legacy_manifest"
    else:
        level = "full" if manifest_ver == 2 else "degraded_legacy_manifest"
    return (True, manifest_ver, level)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 15:
        print(f"ERROR: verify_restore_manifest.py expected 15 positional args, got {len(args)}", file=sys.stderr)
        return 2
    (
        meta_path, actual_sha, base_name, fw, tables, rev,
        venues, offers, policies, policy_digest, req_consistent_str, allow_legacy_str,
        direct_mode_str, target_db_name, expected_source_db,
    ) = args
    try:
        consistent, manifest_ver, level = verify_restore_manifest(
            Path(meta_path),
            actual_sha=actual_sha,
            base_name=base_name,
            flyway_ver=fw,
            table_count=int(tables),
            catalog_rev=int(rev),
            venues=int(venues),
            offers=int(offers),
            policies=int(policies),
            policy_digest=policy_digest,
            require_consistent_snapshot=(req_consistent_str == "true"),
            allow_legacy_manifest=(allow_legacy_str == "true"),
            direct_mode=(direct_mode_str == "true"),
            target_db_name=target_db_name,
            expected_source_db=expected_source_db,
            active_rel_is_null=(os.environ.get("ACTIVE_REL_IS_NULL", "1") == "1"),
            actual_active_rel_raw=os.environ.get("ACTIVE_REL", ""),
            active_rel_row=os.environ.get("ACTIVE_REL_ROW", ""),
        )
    except RestoreManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{'true' if consistent else 'false'}\t{manifest_ver}\t{level}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

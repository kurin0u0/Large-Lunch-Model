#!/usr/bin/env bash
# Encrypted streaming MySQL logical backup (spec docs/05-delivery/deployment-requirements.md §7.3).
# Streams mysqldump -> gzip -> public-key encryption (age or OpenSSL CMS) with zero plaintext on disk.
# Uses dedicated least-privilege llm_backup account (backup-db.env + TLS) by default.
# Key invariants:
#   - Early EXIT trap records failures (including key/lock/credential/manifest errors) to class-specific status files.
#   - Config precedence: process environment > backup.env > defaults (defaults applied ONLY AFTER loading backup.env).
#   - Scheduled backups (prefix=mysql) and pre-deploy backups (prefix=pre) maintain separate status/success markers
#     so a local pre-deploy backup can never mask a failed scheduled or R2 backup.
#   - Shared DB lock ($LUNCH_DB_OPS_LOCK, default $LUNCH_ROOT/staging/db-ops.lock) is independent of BACKUP_DIR
#     and released immediately after dump + post-dump snapshot before R2 upload (which uses a separate r2-ops.lock).
#   - Unique random archive suffix + mktemp part files eliminate same-second concurrent archive collisions.
#   - Verifies actual SELECT DATABASE() equals expected DB_NAME before dump.
#   - Every metadata query checks exit status explicitly (`|| return 1`) and verifies source_policy row count
#     equals SELECT COUNT(*) FROM source_policy so query failures can never be swallowed in $(...).
#   - BACKUP_ALLOW_EMPTY_DB=true is honored ONLY when actual business table count is 0.
#   - Emits versioned manifest_version=2 .meta.json using JSON null (never 'NONE') when active_release_id IS NULL.
set -euo pipefail
umask 077

CI_TEST_MODE=false
BACKUP_RUN_ID="${BACKUP_RUN_ID:-}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ci-test-mode) CI_TEST_MODE=true; shift ;;
    --run-id) BACKUP_RUN_ID="$2"; shift 2 ;;
    -h|--help)
      cat <<'EOF'
Usage: scripts/backup/backup-mysql.sh [--run-id <id>] [--ci-test-mode]
  --run-id <id>     Optional run identifier recorded in latest-*-success.json and .meta.json
  --ci-test-mode    CI/test-only: explicitly authorize BACKUP_TEST_* and BACKUP_DIRECT_MYSQL_* switches
EOF
      exit 0
      ;;
    *) echo "ERROR: Unknown option: $1" >&2; exit 2 ;;
  esac
done

# Reject any test-only environment variables unless --ci-test-mode is explicitly passed (astra-R4-P1-3, astra-R5-P2-7).
_exported_vars=""
if ! _exported_vars="$(compgen -e)"; then
  echo "ERROR: Failed to enumerate exported environment variables (compgen -e)." >&2
  exit 2
fi
while IFS= read -r _var; do
  [[ -z "$_var" ]] && continue
  case "$_var" in
    BACKUP_TEST_*|BACKUP_DIRECT_MYSQL_*)
      if [[ -n "${!_var:-}" && "$CI_TEST_MODE" != "true" ]]; then
        echo "ERROR: Test-only environment variable '${_var}' requires explicit --ci-test-mode flag." >&2
        exit 2
      fi
      ;;
  esac
done <<< "$_exported_vars"

if [[ -n "$BACKUP_RUN_ID" && ! "$BACKUP_RUN_ID" =~ ^[A-Za-z0-9._-]{8,128}$ ]]; then
  echo "ERROR: Invalid --run-id format." >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE_TOOL="${ENV_FILE_TOOL:-$REPO_ROOT/scripts/ops/env_file.py}"
BACKUP_CONFIG_SH="$REPO_ROOT/scripts/ops/backup_config.sh"
FLYWAY_SQL_FILE="$REPO_ROOT/deploy/sql/flyway-latest-version.sql"
RELEASE_MANAGER="$REPO_ROOT/deploy/release_manager.py"

# Initialize ONLY state needed by the early EXIT trap before loading backup.env.
# Do NOT set defaults for BACKUP_DIR/BACKUP_CRYPTO/BACKUP_PUBLIC_KEY/LOCAL_RETENTION_DAYS/R2_REMOTE/R2_RETENTION_DAYS here
# so process environment > backup.env > defaults precedence is preserved (astra-R3-P1-2).
LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
BACKUP_PREFIX="${BACKUP_PREFIX:-mysql}"

EPOCH="$(date +%s)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
STAGE="init"
SUCCESS=false
R2_CONFIGURED="false"
R2_UPLOADED="false"
ARCHIVE=""
PART=""
SHA_PART=""
META_PART=""
DB_LOCK_HELD=false
R2_LOCK_HELD=false
# Populated ONLY after resolve_backup_config validates BACKUP_DIR (astra-R5-P2-9).
STATUS_DIR=""

write_status_file() {
  local target="$1" status="$2" archive_base="$3" r2_cfg="$4" r2_flag="$5" stage_val="$6"
  local target_dir tmp
  target_dir="$(dirname "$target")"
  mkdir -p "$target_dir"
  tmp="$(mktemp "$target_dir/.status.XXXXXXXX")"
  python3 - "$tmp" "$status" "$EPOCH" "$BACKUP_PREFIX" "$archive_base" "$r2_cfg" "$r2_flag" "$stage_val" "$BACKUP_RUN_ID" <<'INNER_PY'
import datetime, json, sys
out_path, status, epoch, prefix, archive_base, r2_cfg, r2_flag, stage_val, run_id = sys.argv[1:10]
payload = {
    "status": status,
    "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "epoch": int(epoch),
    "prefix": prefix,
    "archive": archive_base,
    "r2_configured": r2_cfg == "true",
    "r2_uploaded": r2_flag == "true",
    "stage": stage_val,
}
if run_id:
    payload["run_id"] = run_id
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
  chmod 600 "$tmp"
  mv "$tmp" "$target"
}

record_status() {
  local status="$1" archive_base="$2"
  [[ -n "$STATUS_DIR" ]] || return 0
  if [[ "$BACKUP_PREFIX" == "mysql" ]]; then
    write_status_file "$STATUS_DIR/latest-scheduled-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
    write_status_file "$STATUS_DIR/latest-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
  else
    write_status_file "$STATUS_DIR/latest-${BACKUP_PREFIX}-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
  fi
}

cleanup() {
  if [[ -n "$PART" ]]; then rm -f "$PART"; fi
  if [[ -n "$SHA_PART" ]]; then rm -f "$SHA_PART"; fi
  if [[ -n "$META_PART" ]]; then rm -f "$META_PART"; fi
  if [[ "$DB_LOCK_HELD" == "true" ]]; then
    flock -u 8 >/dev/null 2>&1 || true
    exec 8>&- 2>/dev/null || true
  fi
  if [[ "$R2_LOCK_HELD" == "true" ]]; then
    flock -u 7 >/dev/null 2>&1 || true
    exec 7>&- 2>/dev/null || true
  fi
  if [[ "$SUCCESS" != "true" && -n "$STATUS_DIR" && "$BACKUP_PREFIX" =~ ^[a-z0-9-]+$ ]]; then
    if validate_abs_backup_dir "$STATUS_DIR" >/dev/null 2>&1 && mkdir -p "$STATUS_DIR" 2>/dev/null; then
      local archive_base="none"
      if [[ -n "$ARCHIVE" ]]; then
        archive_base="$(basename "$ARCHIVE")"
      fi
      record_status "failed" "$archive_base" || true
    fi
  fi
}
trap cleanup EXIT

[[ -r "$ENV_FILE_TOOL" ]] || { echo "ERROR: Missing readable env parser: $ENV_FILE_TOOL" >&2; exit 2; }
[[ -r "$BACKUP_CONFIG_SH" ]] || { echo "ERROR: Missing readable backup config helper: $BACKUP_CONFIG_SH" >&2; exit 2; }
# shellcheck source=scripts/ops/backup_config.sh
source "$BACKUP_CONFIG_SH"

stat_mode() {
  stat -c '%a' "$1" 2>/dev/null || stat -f '%Lp' "$1"
}

stat_uid() {
  stat -c '%u' "$1" 2>/dev/null || stat -f '%u' "$1"
}

check_env_perms() {
  local path="$1"
  local perms owner_uid euid dir_path dir_uid dir_perms
  perms="$(stat_mode "$path")"
  if [[ "$perms" != "600" && "$perms" != "400" ]]; then
    echo "Refusing overly permissive env file ($perms): $path" >&2
    exit 3
  fi
  owner_uid="$(stat_uid "$path")"
  euid="$(id -u)"
  if [[ "$euid" != "0" ]]; then
    if [[ "$owner_uid" != "$euid" ]]; then
      echo "Refusing env file owned by unexpected UID $owner_uid (expected $euid): $path" >&2
      exit 3
    fi
  else
    dir_path="$(dirname "$path")"
    dir_uid="$(stat_uid "$dir_path")"
    dir_perms="$(stat_mode "$dir_path")"
    if [[ "$owner_uid" != "0" ]]; then
      if [[ "$owner_uid" != "$dir_uid" || ( "$dir_perms" != "700" && "$dir_perms" != "750" ) ]]; then
        echo "Refusing env file owned by UID $owner_uid in dir (uid=$dir_uid mode=$dir_perms): $path" >&2
        exit 3
      fi
    fi
  fi
}

read_env_val() {
  local file="$1" key="$2"
  python3 "$ENV_FILE_TOOL" get "$file" "$key"
}

STAGE="load_config"
[[ "$BACKUP_PREFIX" =~ ^[a-z0-9-]+$ ]] || { echo "ERROR: Invalid BACKUP_PREFIX: $BACKUP_PREFIX" >&2; exit 2; }

# Shared precedence (process env > backup.env > defaults) + strict absolute BACKUP_DIR check (astra-R4-P2-7, P2-8, astra-R5-P2-9).
resolve_backup_config "$ENV_FILE_TOOL" "$LUNCH_ROOT" "$LUNCH_ENV_DIR"
STATUS_DIR="$BACKUP_DIR"
[[ -r "$FLYWAY_SQL_FILE" ]] || { echo "ERROR: Missing readable Flyway SQL file: $FLYWAY_SQL_FILE" >&2; exit 2; }
[[ -r "$RELEASE_MANAGER" ]] || { echo "ERROR: Missing readable release manager: $RELEASE_MANAGER" >&2; exit 2; }
BACKUP_SKIP_R2="${BACKUP_SKIP_R2:-false}"
BACKUP_ALLOW_ROOT_FALLBACK="${BACKUP_ALLOW_ROOT_FALLBACK:-false}"
BACKUP_ALLOW_EMPTY_DB="${BACKUP_ALLOW_EMPTY_DB:-false}"
BACKUP_SNAPSHOT_RETRIES="${BACKUP_SNAPSHOT_RETRIES:-1}"
EXPECTED_BACKUP_DB_NAME="${EXPECTED_BACKUP_DB_NAME:-}"

[[ "$BACKUP_SNAPSHOT_RETRIES" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid BACKUP_SNAPSHOT_RETRIES: $BACKUP_SNAPSHOT_RETRIES" >&2; exit 2; }

# Test-only switch for CI config precedence verification: prints ONLY the 6 whitelisted config keys and exits 0.
if [[ "${BACKUP_TEST_PRINT_EFFECTIVE_CONFIG:-false}" == "true" ]]; then
  if [[ "$CI_TEST_MODE" != "true" ]]; then
    echo "ERROR: BACKUP_TEST_PRINT_EFFECTIVE_CONFIG requires explicit --ci-test-mode flag." >&2
    exit 2
  fi
  SUCCESS=true
  printf 'BACKUP_CRYPTO=%s\n' "$BACKUP_CRYPTO"
  printf 'BACKUP_PUBLIC_KEY=%s\n' "$BACKUP_PUBLIC_KEY"
  printf 'BACKUP_DIR=%s\n' "$BACKUP_DIR"
  printf 'LOCAL_RETENTION_DAYS=%s\n' "$LOCAL_RETENTION_DAYS"
  printf 'R2_REMOTE=%s\n' "$R2_REMOTE"
  printf 'R2_RETENTION_DAYS=%s\n' "$R2_RETENTION_DAYS"
  exit 0
fi

# Canonical Flyway version query from single source of truth.
FLYWAY_VERSION_SQL="$(tr -d '\n' < "$FLYWAY_SQL_FILE")"
[[ -n "$FLYWAY_VERSION_SQL" ]] || { echo "ERROR: Empty Flyway SQL file: $FLYWAY_SQL_FILE" >&2; exit 2; }

# Direct MySQL snapshot-only test mode (CI/test only; never runs mysqldump/encryption/R2/status writes).
DIRECT_MYSQL_HOST="${BACKUP_DIRECT_MYSQL_HOST:-}"
DIRECT_MYSQL_PORT="${BACKUP_DIRECT_MYSQL_PORT:-}"
DIRECT_SNAPSHOT_TEST_MODE=false
if [[ -n "$DIRECT_MYSQL_HOST" || -n "$DIRECT_MYSQL_PORT" || -n "${BACKUP_DIRECT_MYSQL_USER:-}" || -n "${BACKUP_DIRECT_MYSQL_DB:-}" || "${BACKUP_TEST_EMIT_SNAPSHOT_ONLY:-false}" == "true" || -n "${BACKUP_TEST_MANIFEST_OUT:-}" ]]; then
  if [[ "$CI_TEST_MODE" != "true" ]]; then
    echo "ERROR: Direct MySQL / snapshot test mode requires explicit --ci-test-mode flag." >&2
    exit 2
  fi
  [[ -n "$DIRECT_MYSQL_HOST" && "${BACKUP_TEST_EMIT_SNAPSHOT_ONLY:-false}" == "true" ]] || {
    echo "ERROR: Both BACKUP_DIRECT_MYSQL_HOST and BACKUP_TEST_EMIT_SNAPSHOT_ONLY=true are required for direct snapshot test mode." >&2
    exit 2
  }
  DIRECT_MYSQL_PORT="${DIRECT_MYSQL_PORT:-3306}"
  [[ "$DIRECT_MYSQL_HOST" =~ ^[A-Za-z0-9.:-]+$ ]] || { echo "ERROR: Invalid BACKUP_DIRECT_MYSQL_HOST" >&2; exit 2; }
  [[ "$DIRECT_MYSQL_PORT" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid BACKUP_DIRECT_MYSQL_PORT" >&2; exit 2; }
  DIRECT_MYSQL_USER="${BACKUP_DIRECT_MYSQL_USER:-root}"
  DIRECT_MYSQL_DB="${BACKUP_DIRECT_MYSQL_DB:?BACKUP_DIRECT_MYSQL_DB is required in direct snapshot test mode}"
  [[ "$DIRECT_MYSQL_DB" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid BACKUP_DIRECT_MYSQL_DB" >&2; exit 2; }
  command -v mysql >/dev/null 2>&1 || { echo "ERROR: Host mysql client is required for direct snapshot test mode." >&2; exit 2; }
  DIRECT_SNAPSHOT_TEST_MODE=true
  echo "NOTICE: Direct MySQL snapshot-only mode enabled (CI/test only; target=${DIRECT_MYSQL_HOST}:${DIRECT_MYSQL_PORT}/${DIRECT_MYSQL_DB}); bypassing Docker Compose." >&2
fi

run_mysql_meta_query() {
  local sql="$1"
  if [[ "$DIRECT_SNAPSHOT_TEST_MODE" == "true" ]]; then
    mysql --protocol=TCP -h "$DIRECT_MYSQL_HOST" -P "$DIRECT_MYSQL_PORT" -u "$DIRECT_MYSQL_USER" --default-character-set=utf8mb4 -N -B "$DIRECT_MYSQL_DB" -e "$sql"
  elif [[ "$USE_DEDICATED_USER" == "true" ]]; then
    BACKUP_DB_NAME="$BACKUP_DB_NAME" BACKUP_DB_USER="$BACKUP_DB_USER" BACKUP_DB_PASS="$BACKUP_DB_PASS" BACKUP_SQL="$sql" \
      "${stack[@]}" exec -T -e BACKUP_DB_NAME -e BACKUP_DB_USER -e BACKUP_DB_PASS -e BACKUP_SQL "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$BACKUP_DB_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$BACKUP_DB_USER" -N -B "$BACKUP_DB_NAME" -e "$BACKUP_SQL"'
  else
    BACKUP_SQL="$sql" \
      "${stack[@]}" exec -T -e BACKUP_SQL "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "$BACKUP_SQL"'
  fi
}

# Capture stable catalog/release/policy/counts snapshot.
# Every query checks exit status explicitly (`|| return 1`) so errors are NEVER swallowed inside $(...).
# Uses explicit `active_release_id IS NULL` flag so a business release_id named 'NONE' never collides with NULL.
capture_snapshot_json() {
  local core_row active_rel_is_null active_rel rel_row policy_rows
  core_row="$(run_mysql_meta_query "SELECT DATABASE(), (${FLYWAY_VERSION_SQL}), (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'), (SELECT CASE WHEN active_release_id IS NULL THEN 1 ELSE 0 END FROM catalog_state WHERE state_id=1), (SELECT COALESCE(active_release_id,'') FROM catalog_state WHERE state_id=1), (SELECT COALESCE(catalog_revision,0) FROM catalog_state WHERE state_id=1), (SELECT COUNT(*) FROM catalog_venue), (SELECT COUNT(*) FROM catalog_offer), (SELECT COUNT(*) FROM source_policy), (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM auth_session), (SELECT COUNT(*) FROM ai_request);")" || {
    echo "ERROR: Core metadata snapshot query failed." >&2
    return 1
  }
  [[ -n "$core_row" ]] || { echo "ERROR: Empty metadata query result from MySQL." >&2; return 1; }

  active_rel_is_null="$(printf '%s\n' "$core_row" | awk -F'\t' '{print $4}')" || return 1
  active_rel="$(printf '%s\n' "$core_row" | awk -F'\t' '{print $5}')" || return 1
  rel_row=""
  if [[ "$active_rel_is_null" == "0" ]]; then
    local rel_esc
    rel_esc="$(printf '%s' "$active_rel" | sed "s/'/''/g")" || return 1
    rel_row="$(run_mysql_meta_query "SELECT r.status, COALESCE(r.snapshot_hash,''), COALESCE(r.manifest_hash,''), r.expected_restaurants, r.expected_offers, (SELECT COUNT(*) FROM catalog_venue v WHERE v.release_id = r.release_id), (SELECT COUNT(*) FROM catalog_offer o WHERE o.release_id = r.release_id) FROM catalog_release r WHERE r.release_id = '${rel_esc}';")" || {
      echo "ERROR: active_release metadata query failed." >&2
      return 1
    }
    [[ -n "$rel_row" ]] || { echo "ERROR: active_release_id '${active_rel}' not found in catalog_release." >&2; return 1; }
  elif [[ "$active_rel_is_null" != "1" ]]; then
    echo "ERROR: Unexpected active_release_id NULL flag '${active_rel_is_null}'." >&2
    return 1
  fi

  policy_rows="$(run_mysql_meta_query "SELECT channel, storage_allowed, display_allowed, llm_processing_allowed, COALESCE(DATE_FORMAT(expires_at, '%Y-%m-%dT%H:%i:%s.%f'), 'NULL'), COALESCE(evidence_ref, ''), revision FROM source_policy ORDER BY channel ASC;")" || {
    echo "ERROR: source_policy metadata query failed." >&2
    return 1
  }

  CORE_ROW="$core_row" REL_ROW="$rel_row" POLICY_ROWS="$policy_rows" python3 - <<'INNER_PY' || return 1
import hashlib, json, os, sys

raw_core = os.environ["CORE_ROW"].rstrip("\r\n")
parts = raw_core.split("\t")
if len(parts) != 12:
    print(f"ERROR: Unexpected metadata column count ({len(parts)}): {parts}", file=sys.stderr)
    sys.exit(1)

db, fw, tables, active_is_null, active_rel_raw, rev, venues, offers, policies, users, sessions, aireqs = parts
if active_is_null == "1":
    active_rel = None
    active_release = None
elif active_is_null == "0":
    active_rel = active_rel_raw
    rparts = os.environ.get("REL_ROW", "").rstrip("\r\n").split("\t")
    if len(rparts) != 7:
        print(f"ERROR: Unexpected active_release row ({len(rparts)}): {rparts}", file=sys.stderr)
        sys.exit(1)
    active_release = {
        "release_id": active_rel,
        "status": rparts[0],
        "snapshot_hash": rparts[1],
        "manifest_hash": rparts[2],
        "expected_restaurants": int(rparts[3]),
        "expected_offers": int(rparts[4]),
        "venue_count": int(rparts[5]),
        "offer_count": int(rparts[6]),
    }
else:
    print(f"ERROR: Invalid active_release_is_null flag: {active_is_null!r}", file=sys.stderr)
    sys.exit(1)

policy_lines = [line.strip() for line in os.environ.get("POLICY_ROWS", "").splitlines() if line.strip()]
expected_policy_count = int(policies)
if len(policy_lines) != expected_policy_count:
    print(
        f"ERROR: source_policy row count mismatch during snapshot (fetched={len(policy_lines)}, COUNT(*)={expected_policy_count}).",
        file=sys.stderr,
    )
    sys.exit(1)

policy_text = "\n".join(policy_lines)
policy_digest = hashlib.sha256(policy_text.encode("utf-8")).hexdigest()

snap = {
    "database": db,
    "flyway_version": fw,
    "tables": int(tables),
    "active_release_id": active_rel,
    "catalog_revision": int(rev),
    "active_release": active_release,
    "source_policy_digest": policy_digest,
    "stable_counts": {
        "catalog_venue": int(venues),
        "catalog_offer": int(offers),
        "source_policy": expected_policy_count,
    },
    "observed_counts": {
        "users": int(users),
        "auth_session": int(sessions),
        "ai_request": int(aireqs),
    },
}
print(json.dumps(snap, sort_keys=True, separators=(",", ":")))
INNER_PY
}

write_manifest_v2() {
  local out_path="$1" base_name="$2" sha_hex="$3" consistent_flag="$4" pre_snap="$5" post_snap="$6"
  PRE_SNAP="$pre_snap" POST_SNAP="$post_snap" python3 - "$out_path" "$base_name" "$sha_hex" "$consistent_flag" "$BACKUP_RUN_ID" <<'INNER_PY'
import json, os, sys
out_path, base, sha, consistent_str, run_id = sys.argv[1:6]
pre = json.loads(os.environ["PRE_SNAP"])
post = json.loads(os.environ["POST_SNAP"])
consistent = consistent_str == "true"
doc = {
    "manifest_version": 2,
    "archive": base,
    "sha256": sha,
    "database": post["database"],
    "empty_db_mode": False,
    "flyway_version": post["flyway_version"],
    "tables": post["tables"],
    "catalog_snapshot_consistent": consistent,
    "active_release_id": post["active_release_id"],
    "catalog_revision": post["catalog_revision"],
    "active_release": post["active_release"],
    "source_policy_digest": post["source_policy_digest"],
    "stable_counts": post["stable_counts"],
    "observed_counts": post["observed_counts"],
}
if run_id:
    doc["run_id"] = run_id
if not consistent:
    doc["pre_dump_active_release_id"] = pre["active_release_id"]
    doc["pre_dump_catalog_revision"] = pre["catalog_revision"]
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
}

# Execute direct snapshot-only test mode and exit before touching Docker/encryption/status files.
if [[ "$DIRECT_SNAPSHOT_TEST_MODE" == "true" ]]; then
  if [[ "$CI_TEST_MODE" != "true" ]]; then
    echo "ERROR: Direct snapshot test mode requires explicit --ci-test-mode flag." >&2
    exit 2
  fi
  SUCCESS=true
  snap_json="$(capture_snapshot_json)" || { echo "ERROR: Direct snapshot capture failed." >&2; exit 1; }
  test_out="${BACKUP_TEST_MANIFEST_OUT:-}"
  test_archive="${BACKUP_TEST_ARCHIVE_NAME:-mysql-ci-test.sql.gz.cms}"
  test_sha="${BACKUP_TEST_ARCHIVE_SHA256:-0000000000000000000000000000000000000000000000000000000000000000}"
  if [[ -n "$test_out" ]]; then
    write_manifest_v2 "$test_out" "$test_archive" "$test_sha" "true" "$snap_json" "$snap_json"
  else
    printf '%s\n' "$snap_json"
  fi
  exit 0
fi

if [[ -n "$R2_REMOTE" && "$BACKUP_SKIP_R2" != "true" ]]; then
  R2_CONFIGURED="true"
fi

COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
if [[ -z "${LUNCH_COMPOSE_FILE:-}" ]]; then
  COMPOSE_FILE="$(python3 "$RELEASE_MANAGER" resolve-compose --staging-dir "$LUNCH_ROOT/staging")"
else
  COMPOSE_FILE="$LUNCH_COMPOSE_FILE"
fi
MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"
DB_OPS_LOCK_FILE="${LUNCH_DB_OPS_LOCK:-$LUNCH_ROOT/staging/db-ops.lock}"
R2_OPS_LOCK_FILE="${LUNCH_R2_OPS_LOCK:-$BACKUP_DIR/r2-ops.lock}"

mkdir -p "$BACKUP_DIR" "$(dirname "$DB_OPS_LOCK_FILE")"

STAGE="validate_crypto"
if [[ -z "$BACKUP_PUBLIC_KEY" || ! -r "$BACKUP_PUBLIC_KEY" ]]; then
  echo "ERROR: BACKUP_PUBLIC_KEY must point to a readable public key/cert (got: '$BACKUP_PUBLIC_KEY')" >&2
  exit 2
fi

case "$BACKUP_CRYPTO" in
  age)
    command -v age >/dev/null 2>&1 || { echo "ERROR: age CLI not found" >&2; exit 2; }
    EXT="sql.gz.age"
    ;;
  openssl-cms)
    command -v openssl >/dev/null 2>&1 || { echo "ERROR: openssl CLI not found" >&2; exit 2; }
    EXT="sql.gz.cms"
    ;;
  *)
    echo "ERROR: Unsupported BACKUP_CRYPTO '$BACKUP_CRYPTO' (use 'age' or 'openssl-cms')" >&2
    exit 2
    ;;
esac

STAGE="resolve_credentials"
USE_DEDICATED_USER=false
BACKUP_DB_NAME=""
BACKUP_DB_USER=""
BACKUP_DB_PASS=""
if [[ -s "$LUNCH_ENV_DIR/backup-db.env" ]]; then
  check_env_perms "$LUNCH_ENV_DIR/backup-db.env"
  python3 "$ENV_FILE_TOOL" check "$LUNCH_ENV_DIR/backup-db.env"
  BACKUP_DB_NAME="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_NAME)"
  BACKUP_DB_USER="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_BACKUP_USER)"
  BACKUP_DB_PASS="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_BACKUP_PASSWORD)"
  [[ -n "$BACKUP_DB_NAME" && -n "$BACKUP_DB_USER" && -n "$BACKUP_DB_PASS" ]] || {
    echo "ERROR: Incomplete credentials in $LUNCH_ENV_DIR/backup-db.env" >&2
    exit 3
  }
  USE_DEDICATED_USER=true
elif [[ "$BACKUP_ALLOW_ROOT_FALLBACK" != "true" ]]; then
  echo "ERROR: Missing $LUNCH_ENV_DIR/backup-db.env (dedicated llm_backup account required per spec §5.1)." >&2
  echo "       Run deploy/bootstrap-vps.sh + deploy/init-db-users.sh, or set BACKUP_ALLOW_ROOT_FALLBACK=true explicitly." >&2
  exit 3
fi

# Verify target DB consistency against mysql.env (when readable) and EXPECTED_BACKUP_DB_NAME (when passed by staging.sh).
if [[ -s "$LUNCH_ENV_DIR/mysql.env" ]]; then
  check_env_perms "$LUNCH_ENV_DIR/mysql.env"
  python3 "$ENV_FILE_TOOL" check "$LUNCH_ENV_DIR/mysql.env"
  MYSQL_ENV_DB="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_DATABASE)"
  if [[ "$USE_DEDICATED_USER" == "true" && "$BACKUP_DB_NAME" != "$MYSQL_ENV_DB" ]]; then
    echo "ERROR: backup-db.env DB_NAME ($BACKUP_DB_NAME) does not match mysql.env MYSQL_DATABASE ($MYSQL_ENV_DB)." >&2
    exit 3
  fi
  if [[ -z "$EXPECTED_BACKUP_DB_NAME" ]]; then
    EXPECTED_BACKUP_DB_NAME="$MYSQL_ENV_DB"
  elif [[ "$EXPECTED_BACKUP_DB_NAME" != "$MYSQL_ENV_DB" ]]; then
    echo "ERROR: EXPECTED_BACKUP_DB_NAME ($EXPECTED_BACKUP_DB_NAME) does not match mysql.env MYSQL_DATABASE ($MYSQL_ENV_DB)." >&2
    exit 3
  fi
fi
if [[ "$USE_DEDICATED_USER" == "true" && -n "$EXPECTED_BACKUP_DB_NAME" && "$BACKUP_DB_NAME" != "$EXPECTED_BACKUP_DB_NAME" ]]; then
  echo "ERROR: backup-db.env DB_NAME ($BACKUP_DB_NAME) does not match expected target DB ($EXPECTED_BACKUP_DB_NAME)." >&2
  exit 3
fi

# Satisfy Compose schema placeholders when running exec/ps from cron without release image vars.
export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
cd "$BACKUP_DIR"

stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")

run_mysqldump() {
  if [[ "$USE_DEDICATED_USER" == "true" ]]; then
    BACKUP_DB_NAME="$BACKUP_DB_NAME" BACKUP_DB_USER="$BACKUP_DB_USER" BACKUP_DB_PASS="$BACKUP_DB_PASS" \
      "${stack[@]}" exec -T -e BACKUP_DB_NAME -e BACKUP_DB_USER -e BACKUP_DB_PASS "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$BACKUP_DB_PASS" exec mysqldump --ssl-mode=REQUIRED -h 127.0.0.1 -u "$BACKUP_DB_USER" --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF "$BACKUP_DB_NAME"'
  else
    "${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -h 127.0.0.1 -uroot --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"'
  fi
}

# Coordinate with deploy/staging.sh migration via shared DB lock (independent of BACKUP_DIR).
STAGE="acquire_db_lock"
if command -v flock >/dev/null 2>&1; then
  exec 8>"$DB_OPS_LOCK_FILE"
  flock -w 300 8 || { echo "ERROR: Timed out waiting for DB ops lock ($DB_OPS_LOCK_FILE)" >&2; exit 4; }
  DB_LOCK_HELD=true
elif [[ "$(uname -s)" == "Linux" ]]; then
  echo "ERROR: flock is required on Linux hosts for DB ops mutual exclusion ($DB_OPS_LOCK_FILE)." >&2
  exit 4
fi

# Generate unique archive filename with random suffix + mktemp part files AFTER acquiring lock (astra-R3-P2-8).
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RAND_SUFFIX="$(openssl rand -hex 4)"
ARCHIVE="$BACKUP_DIR/${BACKUP_PREFIX}-${STAMP}-${RAND_SUFFIX}.${EXT}"
BASE="$(basename "$ARCHIVE")"
PART="$(mktemp "$BACKUP_DIR/.${BACKUP_PREFIX}-${STAMP}-${RAND_SUFFIX}.archive.XXXXXXXX")"
SHA_PART="$(mktemp "$BACKUP_DIR/.${BACKUP_PREFIX}-${STAMP}-${RAND_SUFFIX}.sha256.XXXXXXXX")"
META_PART="$(mktemp "$BACKUP_DIR/.${BACKUP_PREFIX}-${STAMP}-${RAND_SUFFIX}.meta.XXXXXXXX")"

# Verify actual connected DATABASE() equals expected target DB before dumping.
STAGE="verify_target_db"
ACTUAL_DB="$(run_mysql_meta_query "SELECT DATABASE();")" || { echo "ERROR: Failed to query MySQL DATABASE()." >&2; exit 1; }
[[ -n "$ACTUAL_DB" ]] || { echo "ERROR: Could not determine active MySQL DATABASE()." >&2; exit 1; }
if [[ -n "$EXPECTED_BACKUP_DB_NAME" && "$ACTUAL_DB" != "$EXPECTED_BACKUP_DB_NAME" ]]; then
  echo "ERROR: Connected MySQL DATABASE() '$ACTUAL_DB' does not match expected DB '$EXPECTED_BACKUP_DB_NAME'." >&2
  exit 3
fi

# Empty DB mode is permitted ONLY when actual business table count is 0 (astra-R3-P2-9).
BIZ_TABLE_COUNT="$(run_mysql_meta_query "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE' AND TABLE_NAME != 'flyway_schema_history';")" || {
  echo "ERROR: Failed to query business table count." >&2
  exit 1
}
[[ "$BIZ_TABLE_COUNT" =~ ^[0-9]+$ ]] || { echo "ERROR: Unexpected business table count: '$BIZ_TABLE_COUNT'" >&2; exit 1; }
EFFECTIVE_EMPTY_DB_MODE=false
if [[ "$BACKUP_ALLOW_EMPTY_DB" == "true" ]]; then
  if (( BIZ_TABLE_COUNT == 0 )); then
    EFFECTIVE_EMPTY_DB_MODE=true
  else
    echo "WARNING: BACKUP_ALLOW_EMPTY_DB=true ignored because database '${ACTUAL_DB}' has ${BIZ_TABLE_COUNT} business table(s); generating full v2 manifest." >&2
  fi
fi

# Dump + bracketed pre/post catalog snapshot (under DB lock, which is released immediately afterward).
STAGE="dump_and_snapshot"
PRE_SNAP=""
POST_SNAP=""
CATALOG_SNAPSHOT_CONSISTENT="false"

do_encrypted_dump() {
  : > "$PART"
  if [[ "$BACKUP_CRYPTO" == "age" ]]; then
    run_mysqldump | gzip -9 | age -R "$BACKUP_PUBLIC_KEY" -o "$PART"
  else
    run_mysqldump | gzip -9 | openssl cms -encrypt -aes256 -binary -outform DER -recip "$BACKUP_PUBLIC_KEY" -out "$PART"
  fi
  test -s "$PART" || { echo "ERROR: Encrypted backup produced empty file" >&2; return 1; }
}

if [[ "$EFFECTIVE_EMPTY_DB_MODE" == "true" ]]; then
  do_encrypted_dump
else
  max_attempts=$(( BACKUP_SNAPSHOT_RETRIES + 1 ))
  attempt=1
  while (( attempt <= max_attempts )); do
    PRE_SNAP="$(capture_snapshot_json)" || { echo "ERROR: Pre-dump snapshot capture failed; aborting backup." >&2; exit 1; }
    do_encrypted_dump
    POST_SNAP="$(capture_snapshot_json)" || { echo "ERROR: Post-dump snapshot capture failed; aborting backup." >&2; exit 1; }
    if PRE_SNAP="$PRE_SNAP" POST_SNAP="$POST_SNAP" python3 - <<'INNER_PY'
import json, os, sys
a = json.loads(os.environ["PRE_SNAP"])
b = json.loads(os.environ["POST_SNAP"])
keys = ("database", "flyway_version", "tables", "active_release_id", "catalog_revision", "active_release", "source_policy_digest", "stable_counts")
sys.exit(0 if all(a[k] == b[k] for k in keys) else 1)
INNER_PY
    then
      CATALOG_SNAPSHOT_CONSISTENT="true"
      break
    fi
    if (( attempt < max_attempts )); then
      echo "NOTICE: Catalog state changed during dump (attempt ${attempt}/${max_attempts}); retrying once for a consistent snapshot..." >&2
    else
      echo "WARNING: Catalog state changed across dump window after ${max_attempts} attempt(s); marking catalog_snapshot_consistent=false in manifest." >&2
    fi
    attempt=$(( attempt + 1 ))
  done
fi

# Release DB ops lock BEFORE checksum/manifest finalization and R2 network I/O so migrations are never blocked by R2.
if [[ "$DB_LOCK_HELD" == "true" ]]; then
  flock -u 8
  exec 8>&-
  DB_LOCK_HELD=false
fi

STAGE="checksum_and_manifest"
HASH="$(python3 -c 'import hashlib, sys; h = hashlib.sha256(); f = open(sys.argv[1], "rb"); [h.update(c) for c in iter(lambda: f.read(1048576), b"")]; f.close(); print(h.hexdigest())' "$PART")"
printf '%s  %s\n' "$HASH" "$BASE" > "$SHA_PART"

if [[ "$EFFECTIVE_EMPTY_DB_MODE" == "true" ]]; then
  python3 - "$META_PART" "$BASE" "$HASH" "$ACTUAL_DB" "$BACKUP_RUN_ID" <<'INNER_PY'
import json, sys
out_path, base, sha, db, run_id = sys.argv[1:6]
doc = {
    "manifest_version": 2,
    "archive": base,
    "sha256": sha,
    "database": db,
    "empty_db_mode": True,
    "catalog_snapshot_consistent": False,
}
if run_id:
    doc["run_id"] = run_id
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
else
  write_manifest_v2 "$META_PART" "$BASE" "$HASH" "$CATALOG_SNAPSHOT_CONSISTENT" "$PRE_SNAP" "$POST_SNAP"
fi
test -s "$META_PART" || { echo "ERROR: Failed to generate backup manifest $META_PART" >&2; exit 1; }

# Atomically move verified archive, checksum, and manifest into place, then strictly verify checksum on disk.
mv "$PART" "$ARCHIVE"; PART=""
mv "$SHA_PART" "${ARCHIVE}.sha256"; SHA_PART=""
mv "$META_PART" "${ARCHIVE}.meta.json"; META_PART=""

python3 - "$ARCHIVE" "${ARCHIVE}.sha256" <<'INNER_PY'
import hashlib, os, re, sys
archive_path, sha_path = sys.argv[1:3]
expected_name = os.path.basename(archive_path)
lines = [ln for ln in open(sha_path, encoding="utf-8").read().splitlines() if ln.strip()]
if len(lines) != 1:
    sys.exit(f"ERROR: Expected 1 checksum entry in {sha_path}, found {len(lines)}")
m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", lines[0])
if not m or m.group(2) != expected_name:
    sys.exit(f"ERROR: Checksum entry filename mismatch in {sha_path}")
h = hashlib.sha256()
with open(archive_path, "rb") as fh:
    for chunk in iter(lambda: fh.read(1048576), b""):
        h.update(chunk)
if h.hexdigest().lower() != m.group(1).lower():
    sys.exit(f"ERROR: Checksum mismatch for {archive_path}")
INNER_PY

# Phase 2: off-host encrypted upload + verification to Cloudflare R2 under separate R2 lock.
if [[ "$R2_CONFIGURED" == "true" ]]; then
  STAGE="r2_upload"
  command -v rclone >/dev/null 2>&1 || { echo "ERROR: R2_REMOTE set but rclone not installed" >&2; exit 1; }
  if command -v flock >/dev/null 2>&1; then
    exec 7>"$R2_OPS_LOCK_FILE"
    flock -w 600 7 || { echo "ERROR: Timed out waiting for R2 ops lock ($R2_OPS_LOCK_FILE)" >&2; exit 4; }
    R2_LOCK_HELD=true
  fi
  rclone copyto "$ARCHIVE" "${R2_REMOTE}/${BASE}"
  rclone copyto "${ARCHIVE}.sha256" "${R2_REMOTE}/${BASE}.sha256"
  rclone copyto "${ARCHIVE}.meta.json" "${R2_REMOTE}/${BASE}.meta.json"
  rclone check "$ARCHIVE" "${R2_REMOTE}/" --one-way >/dev/null
  if [[ "$R2_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( R2_RETENTION_DAYS > 0 )); then
    # Strictly scope deletion to backup objects created by this script (never touch audit archives).
    rclone delete "$R2_REMOTE" \
      --include 'mysql-*.sql.gz.*' \
      --include 'pre-*.sql.gz.*' \
      --min-age "${R2_RETENTION_DAYS}d"
  fi
  R2_UPLOADED="true"
  if [[ "$R2_LOCK_HELD" == "true" ]]; then
    flock -u 7
    exec 7>&-
    R2_LOCK_HELD=false
  fi
fi

# Publish success markers ONLY after checksum verification, manifest generation, and enabled R2 verification succeeded.
STAGE="done"
if [[ "$BACKUP_PREFIX" == "mysql" ]]; then
  write_status_file "$BACKUP_DIR/latest-scheduled-success.json" "ok" "$BASE" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
  write_status_file "$BACKUP_DIR/latest-success.json" "ok" "$BASE" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
else
  write_status_file "$BACKUP_DIR/latest-${BACKUP_PREFIX}-success.json" "ok" "$BASE" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
fi
record_status "ok" "$BASE"
SUCCESS=true

# Local short retention (covers both scheduled mysql-* and pre-deploy pre-* encrypted backups).
if [[ "$LOCAL_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( LOCAL_RETENTION_DAYS > 0 )); then
  find "$BACKUP_DIR" -maxdepth 1 -type f \
    \( -name 'mysql-*.sql.gz.age*' -o -name 'mysql-*.sql.gz.cms*' -o -name 'pre-*.sql.gz.age*' -o -name 'pre-*.sql.gz.cms*' \) \
    -mtime "+${LOCAL_RETENTION_DAYS}" -delete
fi

if [[ "$R2_UPLOADED" == "true" ]]; then
  echo "OK: Encrypted backup created and verified on R2: ${R2_REMOTE}/${BASE} (catalog_snapshot_consistent=${CATALOG_SNAPSHOT_CONSISTENT})"
else
  echo "OK: Encrypted backup created and checksum-verified locally: $ARCHIVE (catalog_snapshot_consistent=${CATALOG_SNAPSHOT_CONSISTENT})"
fi

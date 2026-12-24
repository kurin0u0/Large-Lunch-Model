#!/usr/bin/env bash
# Encrypted streaming MySQL logical backup (spec docs/05-delivery/deployment-requirements.md §7.3).
# Streams mysqldump -> gzip -> public-key encryption (age or OpenSSL CMS) with zero plaintext on disk.
# Uses dedicated least-privilege llm_backup account (backup-db.env + TLS) by default.
# Key invariants:
#   - Early EXIT trap records failures (including key/lock/credential/manifest errors) to class-specific status files.
#   - Scheduled backups (prefix=mysql) and pre-deploy backups (prefix=pre) maintain separate status/success markers
#     so a local pre-deploy backup can never mask a failed scheduled or R2 backup.
#   - Shared DB lock ($LUNCH_DB_OPS_LOCK, default $LUNCH_ROOT/staging/db-ops.lock) is independent of BACKUP_DIR
#     and released immediately after dump + post-dump snapshot before R2 upload (which uses a separate r2-ops.lock).
#   - Verifies actual SELECT DATABASE() equals expected DB_NAME before dump.
#   - Brackets mysqldump with pre/post stable catalog/release/policy snapshots (retrying once on mismatch) and
#     requires a valid .meta.json manifest (unless BACKUP_ALLOW_EMPTY_DB=true).
set -euo pipefail
umask 077

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
BACKUP_DIR="${BACKUP_DIR:-$LUNCH_ROOT/backups}"
BACKUP_PREFIX="${BACKUP_PREFIX:-mysql}"
BACKUP_CRYPTO="${BACKUP_CRYPTO:-openssl-cms}"
BACKUP_PUBLIC_KEY="${BACKUP_PUBLIC_KEY:-}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-3}"
R2_REMOTE="${R2_REMOTE:-}"
R2_RETENTION_DAYS="${R2_RETENTION_DAYS:-7}"
BACKUP_SKIP_R2="${BACKUP_SKIP_R2:-false}"
BACKUP_ALLOW_ROOT_FALLBACK="${BACKUP_ALLOW_ROOT_FALLBACK:-false}"
BACKUP_ALLOW_EMPTY_DB="${BACKUP_ALLOW_EMPTY_DB:-false}"
BACKUP_SNAPSHOT_RETRIES="${BACKUP_SNAPSHOT_RETRIES:-1}"
EXPECTED_BACKUP_DB_NAME="${EXPECTED_BACKUP_DB_NAME:-}"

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

write_status_file() {
  local target="$1" status="$2" archive_base="$3" r2_cfg="$4" r2_flag="$5" stage_val="$6"
  local tmp
  mkdir -p "$(dirname "$target")"
  tmp="$(mktemp "$BACKUP_DIR/.status.XXXXXXXX")"
  python3 - "$tmp" "$status" "$EPOCH" "$BACKUP_PREFIX" "$archive_base" "$r2_cfg" "$r2_flag" "$stage_val" <<'INNER_PY'
import datetime, json, sys
out_path, status, epoch, prefix, archive_base, r2_cfg, r2_flag, stage_val = sys.argv[1:9]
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
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(payload, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
  chmod 600 "$tmp"
  mv "$tmp" "$target"
}

record_status() {
  local status="$1" archive_base="$2"
  if [[ "$BACKUP_PREFIX" == "mysql" ]]; then
    write_status_file "$BACKUP_DIR/latest-scheduled-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
    write_status_file "$BACKUP_DIR/latest-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
  else
    write_status_file "$BACKUP_DIR/latest-${BACKUP_PREFIX}-status.json" "$status" "$archive_base" "$R2_CONFIGURED" "$R2_UPLOADED" "$STAGE"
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
  if [[ "$SUCCESS" != "true" && -n "${BACKUP_DIR:-}" && "$BACKUP_PREFIX" =~ ^[a-z0-9-]+$ ]]; then
    if mkdir -p "$BACKUP_DIR" 2>/dev/null; then
      local archive_base="none"
      if [[ -n "$ARCHIVE" ]]; then
        archive_base="$(basename "$ARCHIVE")"
      fi
      record_status "failed" "$archive_base" || true
    fi
  fi
}
trap cleanup EXIT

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
  awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { if (!found) exit 1 }' "$file"
}

# Safe allowlist parser for backup.env (never executes arbitrary shell code).
load_backup_env() {
  local file="$1"
  check_env_perms "$file"
  local line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^([A-Z0-9_]+)=(.*)$ ]] || { echo "Refusing malformed line in $file" >&2; exit 3; }
    key="${BASH_REMATCH[1]}"
    val="${BASH_REMATCH[2]}"
    case "$key" in
      BACKUP_CRYPTO|BACKUP_PUBLIC_KEY|BACKUP_DIR|LOCAL_RETENTION_DAYS|R2_REMOTE|R2_RETENTION_DAYS)
        if [[ -z "${!key:-}" ]]; then
          export "${key}=${val}"
        fi
        ;;
      *)
        echo "Refusing non-whitelisted key '$key' in $file" >&2
        exit 3
        ;;
    esac
  done < "$file"
}

STAGE="load_config"
[[ "$BACKUP_PREFIX" =~ ^[a-z0-9-]+$ ]] || { echo "ERROR: Invalid BACKUP_PREFIX: $BACKUP_PREFIX" >&2; exit 2; }
[[ "$BACKUP_SNAPSHOT_RETRIES" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid BACKUP_SNAPSHOT_RETRIES: $BACKUP_SNAPSHOT_RETRIES" >&2; exit 2; }

if [[ -z "${BACKUP_SKIP_ENV_FILE:-}" && -e "$LUNCH_ENV_DIR/backup.env" ]]; then
  load_backup_env "$LUNCH_ENV_DIR/backup.env"
fi

if [[ -n "$R2_REMOTE" && "$BACKUP_SKIP_R2" != "true" ]]; then
  R2_CONFIGURED="true"
fi

COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
if [[ -z "${LUNCH_COMPOSE_FILE:-}" ]]; then
  if [[ -r "$LUNCH_ROOT/staging/current/compose.staging.yaml" ]]; then
    COMPOSE_FILE="$LUNCH_ROOT/staging/current/compose.staging.yaml"
  else
    COMPOSE_FILE="$LUNCH_ROOT/staging/compose.staging.yaml"
  fi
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

ARCHIVE="$BACKUP_DIR/${BACKUP_PREFIX}-${STAMP}.${EXT}"
PART="${ARCHIVE}.part"
SHA_PART="${ARCHIVE}.sha256.part"
META_PART="${ARCHIVE}.meta.json.part"
BASE="$(basename "$ARCHIVE")"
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

run_mysql_meta_query() {
  local sql="$1"
  if [[ "$USE_DEDICATED_USER" == "true" ]]; then
    BACKUP_DB_NAME="$BACKUP_DB_NAME" BACKUP_DB_USER="$BACKUP_DB_USER" BACKUP_DB_PASS="$BACKUP_DB_PASS" BACKUP_SQL="$sql" \
      "${stack[@]}" exec -T -e BACKUP_DB_NAME -e BACKUP_DB_USER -e BACKUP_DB_PASS -e BACKUP_SQL "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$BACKUP_DB_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$BACKUP_DB_USER" -N -B "$BACKUP_DB_NAME" -e "$BACKUP_SQL"'
  else
    BACKUP_SQL="$sql" \
      "${stack[@]}" exec -T -e BACKUP_SQL "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "$BACKUP_SQL"'
  fi
}

# Canonical Flyway version query (ordered by installed_rank, never string MAX(version)).
FLYWAY_VERSION_SQL="SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE')"

capture_snapshot_json() {
  local core_row active_rel rel_row policy_rows
  core_row="$(run_mysql_meta_query "SELECT DATABASE(), (${FLYWAY_VERSION_SQL}), (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'), (SELECT COALESCE(active_release_id,'NONE') FROM catalog_state WHERE state_id=1), (SELECT COALESCE(catalog_revision,0) FROM catalog_state WHERE state_id=1), (SELECT COUNT(*) FROM catalog_venue), (SELECT COUNT(*) FROM catalog_offer), (SELECT COUNT(*) FROM source_policy), (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM auth_session), (SELECT COUNT(*) FROM ai_request);")"
  [[ -n "$core_row" ]] || { echo "ERROR: Empty metadata query result from MySQL." >&2; return 1; }

  active_rel="$(printf '%s\n' "$core_row" | awk -F'\t' '{print $4}')"
  rel_row=""
  if [[ -n "$active_rel" && "$active_rel" != "NONE" ]]; then
    local rel_esc
    rel_esc="$(printf '%s' "$active_rel" | sed "s/'/''/g")"
    rel_row="$(run_mysql_meta_query "SELECT r.status, COALESCE(r.snapshot_hash,''), COALESCE(r.manifest_hash,''), r.expected_restaurants, r.expected_offers, (SELECT COUNT(*) FROM catalog_venue v WHERE v.release_id = r.release_id), (SELECT COUNT(*) FROM catalog_offer o WHERE o.release_id = r.release_id) FROM catalog_release r WHERE r.release_id = '${rel_esc}';")"
    [[ -n "$rel_row" ]] || { echo "ERROR: active_release_id '${active_rel}' not found in catalog_release." >&2; return 1; }
  fi

  policy_rows="$(run_mysql_meta_query "SELECT channel, storage_allowed, display_allowed, llm_processing_allowed, COALESCE(DATE_FORMAT(expires_at, '%Y-%m-%dT%H:%i:%s.%f'), 'NULL'), COALESCE(evidence_ref, ''), revision FROM source_policy ORDER BY channel ASC;")"

  CORE_ROW="$core_row" REL_ROW="$rel_row" POLICY_ROWS="$policy_rows" python3 - <<'INNER_PY'
import hashlib, json, os, sys

parts = os.environ["CORE_ROW"].strip().split("\t")
if len(parts) != 11:
    print(f"ERROR: Unexpected metadata column count ({len(parts)}): {parts}", file=sys.stderr)
    sys.exit(1)

db, fw, tables, active_rel, rev, venues, offers, policies, users, sessions, aireqs = parts
active_release = None
if active_rel != "NONE":
    rparts = os.environ.get("REL_ROW", "").strip().split("\t")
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

policy_text = "\n".join(line.strip() for line in os.environ.get("POLICY_ROWS", "").splitlines() if line.strip())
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
        "source_policy": int(policies),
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

# Verify actual connected DATABASE() equals expected target DB before dumping.
STAGE="verify_target_db"
ACTUAL_DB="$(run_mysql_meta_query "SELECT DATABASE();")"
[[ -n "$ACTUAL_DB" ]] || { echo "ERROR: Could not determine active MySQL DATABASE()." >&2; exit 1; }
if [[ -n "$EXPECTED_BACKUP_DB_NAME" && "$ACTUAL_DB" != "$EXPECTED_BACKUP_DB_NAME" ]]; then
  echo "ERROR: Connected MySQL DATABASE() '$ACTUAL_DB' does not match expected DB '$EXPECTED_BACKUP_DB_NAME'." >&2
  exit 3
fi

# Dump + bracketed pre/post catalog snapshot (under DB lock, which is released immediately afterward).
STAGE="dump_and_snapshot"
PRE_SNAP=""
POST_SNAP=""
CATALOG_SNAPSHOT_CONSISTENT="false"

do_encrypted_dump() {
  rm -f "$PART"
  if [[ "$BACKUP_CRYPTO" == "age" ]]; then
    run_mysqldump | gzip -9 | age -R "$BACKUP_PUBLIC_KEY" -o "$PART"
  else
    run_mysqldump | gzip -9 | openssl cms -encrypt -aes256 -binary -outform DER -recip "$BACKUP_PUBLIC_KEY" -out "$PART"
  fi
  test -s "$PART" || { echo "ERROR: Encrypted backup produced empty file" >&2; return 1; }
}

if [[ "$BACKUP_ALLOW_EMPTY_DB" == "true" ]]; then
  do_encrypted_dump
else
  max_attempts=$(( BACKUP_SNAPSHOT_RETRIES + 1 ))
  attempt=1
  while (( attempt <= max_attempts )); do
    PRE_SNAP="$(capture_snapshot_json)"
    do_encrypted_dump
    POST_SNAP="$(capture_snapshot_json)"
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

if [[ "$BACKUP_ALLOW_EMPTY_DB" == "true" ]]; then
  python3 - "$META_PART" "$BASE" "$HASH" "$ACTUAL_DB" <<'INNER_PY'
import json, sys
out_path, base, sha, db = sys.argv[1:5]
doc = {
    "archive": base,
    "sha256": sha,
    "database": db,
    "empty_db_mode": True,
    "catalog_snapshot_consistent": False,
}
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
else
  PRE_SNAP="$PRE_SNAP" POST_SNAP="$POST_SNAP" python3 - "$META_PART" "$BASE" "$HASH" "$CATALOG_SNAPSHOT_CONSISTENT" <<'INNER_PY'
import json, os, sys
out_path, base, sha, consistent_str = sys.argv[1:5]
pre = json.loads(os.environ["PRE_SNAP"])
post = json.loads(os.environ["POST_SNAP"])
consistent = consistent_str == "true"
doc = {
    "archive": base,
    "sha256": sha,
    "database": post["database"],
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
if not consistent:
    doc["pre_dump_active_release_id"] = pre["active_release_id"]
    doc["pre_dump_catalog_revision"] = pre["catalog_revision"]
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, separators=(",", ":"))
    fh.write("\n")
INNER_PY
fi
test -s "$META_PART" || { echo "ERROR: Failed to generate backup manifest $META_PART" >&2; exit 1; }

# Atomically move verified archive, checksum, and manifest into place, then strictly verify checksum on disk.
mv "$PART" "$ARCHIVE"
mv "$SHA_PART" "${ARCHIVE}.sha256"
mv "$META_PART" "${ARCHIVE}.meta.json"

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

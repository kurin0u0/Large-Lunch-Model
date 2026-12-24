#!/usr/bin/env bash
# Encrypted streaming MySQL logical backup (spec docs/05-delivery/deployment-requirements.md §7.3).
# Streams mysqldump -> gzip -> public-key encryption (age or OpenSSL CMS) with zero plaintext on disk.
# Uses dedicated least-privilege llm_backup account (backup-db.env + TLS) by default.
# Writes latest-success.json ONLY after ciphertext, .sha256 verification, .meta.json, and enabled R2 check succeed.
set -euo pipefail
umask 077

check_env_perms() {
  local path="$1"
  local perms
  perms=$(stat -c '%a' "$path" 2>/dev/null || stat -f '%Lp' "$path")
  if [[ "$perms" != "600" && "$perms" != "400" ]]; then
    echo "Refusing overly permissive env file ($perms): $path" >&2
    exit 3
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

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
if [[ -z "${BACKUP_SKIP_ENV_FILE:-}" && -e "$LUNCH_ENV_DIR/backup.env" ]]; then
  load_backup_env "$LUNCH_ENV_DIR/backup.env"
fi

COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
COMPOSE_FILE="${LUNCH_COMPOSE_FILE:-$LUNCH_ROOT/staging/compose.staging.yaml}"
MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"
BACKUP_DIR="${BACKUP_DIR:-$LUNCH_ROOT/backups}"
BACKUP_PREFIX="${BACKUP_PREFIX:-mysql}"
BACKUP_CRYPTO="${BACKUP_CRYPTO:-openssl-cms}"
BACKUP_PUBLIC_KEY="${BACKUP_PUBLIC_KEY:-}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-3}"
R2_REMOTE="${R2_REMOTE:-}"
R2_RETENTION_DAYS="${R2_RETENTION_DAYS:-7}"
BACKUP_SKIP_R2="${BACKUP_SKIP_R2:-false}"
BACKUP_ALLOW_ROOT_FALLBACK="${BACKUP_ALLOW_ROOT_FALLBACK:-false}"

[[ "$BACKUP_PREFIX" =~ ^[a-z0-9-]+$ ]] || { echo "ERROR: Invalid BACKUP_PREFIX: $BACKUP_PREFIX" >&2; exit 2; }
if [[ -z "$BACKUP_PUBLIC_KEY" || ! -r "$BACKUP_PUBLIC_KEY" ]]; then
  echo "ERROR: BACKUP_PUBLIC_KEY must point to a readable public key/cert (got: '$BACKUP_PUBLIC_KEY')" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"

# Coordinate with deploy/staging.sh migration so mysqldump never collides with Flyway DDL.
if command -v flock >/dev/null 2>&1; then
  exec 8>"$BACKUP_DIR/db-ops.lock"
  flock -w 300 8 || { echo "ERROR: Timed out waiting for DB ops lock ($BACKUP_DIR/db-ops.lock)" >&2; exit 4; }
fi

# Resolve DB credentials: prefer dedicated least-privilege llm_backup (backup-db.env + REQUIRE SSL).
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

# Satisfy Compose schema placeholders when running exec/ps from cron without release image vars.
export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
cd "$BACKUP_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
EPOCH="$(date +%s)"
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

ARCHIVE="$BACKUP_DIR/${BACKUP_PREFIX}-${STAMP}.${EXT}"
PART="${ARCHIVE}.part"
SHA_PART="${ARCHIVE}.sha256.part"
META_PART="${ARCHIVE}.meta.json.part"
SUCCESS=false

write_status_file() {
  local target="$1" status="$2" archive_base="$3" r2_flag="$4"
  local tmp
  tmp="$(mktemp "$BACKUP_DIR/.status.XXXXXXXX")"
  cat > "$tmp" <<EOF
{"status":"${status}","ts":"$(date -u +%Y-%m-%dT%H:%M:%SZ)","epoch":${EPOCH},"prefix":"${BACKUP_PREFIX}","archive":"${archive_base}","r2_uploaded":${r2_flag}}
EOF
  chmod 600 "$tmp"
  mv "$tmp" "$target"
}

cleanup() {
  rm -f "$PART" "$SHA_PART" "$META_PART"
  if [[ "$SUCCESS" != "true" ]]; then
    write_status_file "$BACKUP_DIR/latest-status.json" "failed" "$(basename "$ARCHIVE")" "false" || true
  fi
}
trap cleanup EXIT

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

# Capture non-PII verification manifest:
#   - Stable fields (exact-checked on restore): Flyway version (ordered by installed_rank, never string MAX(version)),
#     base table count (DDL blocked by db-ops.lock), catalog_state revision/release, and published catalog/policy counts.
#   - Observed fields (informational only; NOT exact-checked on restore because live writes to users/auth_session/ai_request
#     can occur between this metadata query and mysqldump --single-transaction).
FLYWAY_VERSION_SQL="SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE')"
META_ROW="$(run_mysql_meta_query "SELECT (${FLYWAY_VERSION_SQL}), (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'), (SELECT COALESCE(active_release_id,'NONE') FROM catalog_state WHERE state_id=1), (SELECT COALESCE(catalog_revision,0) FROM catalog_state WHERE state_id=1), (SELECT COUNT(*) FROM catalog_venue), (SELECT COUNT(*) FROM catalog_offer), (SELECT COUNT(*) FROM source_policy), (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM auth_session), (SELECT COUNT(*) FROM ai_request);" 2>/dev/null || true)"

if [[ "$BACKUP_CRYPTO" == "age" ]]; then
  run_mysqldump | gzip -9 | age -R "$BACKUP_PUBLIC_KEY" -o "$PART"
else
  run_mysqldump | gzip -9 | openssl cms -encrypt -aes256 -binary -outform DER -recip "$BACKUP_PUBLIC_KEY" -out "$PART"
fi

test -s "$PART" || { echo "ERROR: Encrypted backup produced empty file" >&2; exit 1; }

BASE="$(basename "$ARCHIVE")"
if command -v sha256sum >/dev/null 2>&1; then
  HASH="$(sha256sum "$PART" | awk '{print $1}')"
else
  HASH="$(shasum -a 256 "$PART" | awk '{print $1}')"
fi
printf '%s  %s\n' "$HASH" "$BASE" > "$SHA_PART"

if [[ -n "$META_ROW" ]]; then
  read -r m_fw m_tables m_rel m_rev m_venues m_offers m_policies m_users m_sessions m_aireqs <<< "$META_ROW"
  cat > "$META_PART" <<EOF
{"archive":"${BASE}","sha256":"${HASH}","flyway_version":"${m_fw}","tables":${m_tables},"active_release_id":"${m_rel}","catalog_revision":${m_rev},"stable_counts":{"catalog_venue":${m_venues},"catalog_offer":${m_offers},"source_policy":${m_policies}},"observed_counts":{"users":${m_users},"auth_session":${m_sessions},"ai_request":${m_aireqs}}}
EOF
fi

# Atomically move verified archive, checksum, and manifest into place, then verify checksum on disk.
mv "$PART" "$ARCHIVE"
mv "$SHA_PART" "${ARCHIVE}.sha256"
if [[ -s "$META_PART" ]]; then
  mv "$META_PART" "${ARCHIVE}.meta.json"
fi

if command -v sha256sum >/dev/null 2>&1; then
  (cd "$BACKUP_DIR" && sha256sum -c "${BASE}.sha256" >/dev/null)
else
  (cd "$BACKUP_DIR" && shasum -a 256 -c "${BASE}.sha256" >/dev/null)
fi

# Phase 2: off-host encrypted upload + verification to Cloudflare R2 before publishing success marker.
R2_UPLOADED="false"
if [[ -n "$R2_REMOTE" && "$BACKUP_SKIP_R2" != "true" ]]; then
  command -v rclone >/dev/null 2>&1 || { echo "ERROR: R2_REMOTE set but rclone not installed" >&2; exit 1; }
  rclone copyto "$ARCHIVE" "${R2_REMOTE}/${BASE}"
  rclone copyto "${ARCHIVE}.sha256" "${R2_REMOTE}/${BASE}.sha256"
  if [[ -s "${ARCHIVE}.meta.json" ]]; then
    rclone copyto "${ARCHIVE}.meta.json" "${R2_REMOTE}/${BASE}.meta.json"
  fi
  rclone check "$ARCHIVE" "${R2_REMOTE}/" --one-way >/dev/null
  if [[ "$R2_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( R2_RETENTION_DAYS > 0 )); then
    # Strictly scope deletion to backup objects created by this script (never touch audit archives).
    rclone delete "$R2_REMOTE" \
      --include 'mysql-*.sql.gz.*' \
      --include 'pre-*.sql.gz.*' \
      --min-age "${R2_RETENTION_DAYS}d"
  fi
  R2_UPLOADED="true"
fi

# Publish success markers ONLY after checksum verification and enabled R2 verification succeeded.
if [[ "$BACKUP_PREFIX" == "mysql" ]]; then
  write_status_file "$BACKUP_DIR/latest-success.json" "ok" "$BASE" "$R2_UPLOADED"
fi
write_status_file "$BACKUP_DIR/latest-status.json" "ok" "$BASE" "$R2_UPLOADED"
SUCCESS=true

# Local short retention (covers both scheduled mysql-* and pre-deploy pre-* encrypted backups).
if [[ "$LOCAL_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( LOCAL_RETENTION_DAYS > 0 )); then
  find "$BACKUP_DIR" -maxdepth 1 -type f \
    \( -name 'mysql-*.sql.gz.age*' -o -name 'mysql-*.sql.gz.cms*' -o -name 'pre-*.sql.gz.age*' -o -name 'pre-*.sql.gz.cms*' \) \
    -mtime "+${LOCAL_RETENTION_DAYS}" -delete
fi

if [[ "$R2_UPLOADED" == "true" ]]; then
  echo "OK: Encrypted backup created and verified on R2: ${R2_REMOTE}/${BASE}"
else
  echo "OK: Encrypted backup created and checksum-verified locally: $ARCHIVE"
fi

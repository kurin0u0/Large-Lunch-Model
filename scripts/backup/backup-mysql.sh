#!/usr/bin/env bash
# Encrypted streaming MySQL logical backup (spec docs/05-delivery/deployment-requirements.md §7.3).
# Streams mysqldump -> gzip -> public-key encryption (age or OpenSSL CMS) with zero plaintext on disk.
# Uploads encrypted archive to Cloudflare R2 via rclone when R2_REMOTE is configured (Phase 2).
set -euo pipefail
umask 077

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
if [[ -z "${BACKUP_SKIP_ENV_FILE:-}" && -r "$LUNCH_ENV_DIR/backup.env" ]]; then
  # shellcheck disable=SC1091
  source "$LUNCH_ENV_DIR/backup.env"
fi

COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
COMPOSE_FILE="${LUNCH_COMPOSE_FILE:-$LUNCH_ROOT/staging/compose.staging.yaml}"
MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"
BACKUP_DIR="${BACKUP_DIR:-$LUNCH_ROOT/backups}"
BACKUP_CRYPTO="${BACKUP_CRYPTO:-openssl-cms}"
BACKUP_PUBLIC_KEY="${BACKUP_PUBLIC_KEY:-}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-3}"
R2_REMOTE="${R2_REMOTE:-}"
R2_RETENTION_DAYS="${R2_RETENTION_DAYS:-7}"

if [[ -z "$BACKUP_PUBLIC_KEY" || ! -r "$BACKUP_PUBLIC_KEY" ]]; then
  echo "ERROR: BACKUP_PUBLIC_KEY must point to a readable public key/cert (got: '$BACKUP_PUBLIC_KEY')" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"
# Satisfy Compose schema placeholders when running exec/ps from cron without release image vars.
export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
cd "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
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

ARCHIVE="$BACKUP_DIR/mysql-${STAMP}.${EXT}"
PART="${ARCHIVE}.part"
trap 'rm -f "$PART" "${ARCHIVE}.sha256.part"' EXIT

stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")

if [[ "$BACKUP_CRYPTO" == "age" ]]; then
  "${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' \
    | gzip -9 \
    | age -R "$BACKUP_PUBLIC_KEY" -o "$PART"
else
  "${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' \
    | gzip -9 \
    | openssl cms -encrypt -aes256 -binary -outform DER -recip "$BACKUP_PUBLIC_KEY" -out "$PART"
fi

test -s "$PART" || { echo "ERROR: Encrypted backup produced empty file" >&2; exit 1; }
mv "$PART" "$ARCHIVE"

if command -v sha256sum >/dev/null 2>&1; then
  (cd "$BACKUP_DIR" && sha256sum "$(basename "$ARCHIVE")") > "${ARCHIVE}.sha256.part"
else
  (cd "$BACKUP_DIR" && shasum -a 256 "$(basename "$ARCHIVE")") > "${ARCHIVE}.sha256.part"
fi
mv "${ARCHIVE}.sha256.part" "${ARCHIVE}.sha256"

# Local short retention (default 3 days per spec §7.3).
if [[ "$LOCAL_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( LOCAL_RETENTION_DAYS > 0 )); then
  find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'mysql-*.sql.gz.age*' -o -name 'mysql-*.sql.gz.cms*' \) \
    -mtime "+${LOCAL_RETENTION_DAYS}" -delete
fi

# Phase 2: off-host encrypted upload to Cloudflare R2.
if [[ -n "$R2_REMOTE" ]]; then
  command -v rclone >/dev/null 2>&1 || { echo "ERROR: R2_REMOTE set but rclone not installed" >&2; exit 1; }
  BASE="$(basename "$ARCHIVE")"
  rclone copyto "$ARCHIVE" "${R2_REMOTE}/${BASE}"
  rclone copyto "${ARCHIVE}.sha256" "${R2_REMOTE}/${BASE}.sha256"
  rclone check "$ARCHIVE" "${R2_REMOTE}/" --one-way >/dev/null
  if [[ "$R2_RETENTION_DAYS" =~ ^[0-9]+$ ]] && (( R2_RETENTION_DAYS > 0 )); then
    rclone delete "$R2_REMOTE" --min-age "${R2_RETENTION_DAYS}d"
  fi
  echo "OK: Encrypted backup created and verified on R2: ${R2_REMOTE}/${BASE}"
else
  echo "OK: Encrypted backup created locally (R2_REMOTE unset, Phase 2 off-host upload pending): $ARCHIVE"
fi

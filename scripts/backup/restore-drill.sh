#!/usr/bin/env bash
# Isolated MySQL encrypted backup restore drill (spec docs/05-delivery/deployment-requirements.md §7.3 & §8).
# Decrypts and restores an encrypted backup into a completely isolated ephemeral MySQL container
# (zero host ports, --network none, zero plaintext SQL on disk), verifies schema & core tables,
# optionally replays post-backup deletion/revocation audit SQL, and reports measured RTO.
set -euo pipefail
umask 077

BACKUP_FILE=""
PRIVATE_KEY=""
DB_NAME="large_lunch_restore_drill"
REPLAY_SQL=""
MYSQL_IMAGE="mysql:8.4.13@sha256:2eefa37102820b382a2655dd5f0d3c237dc9e7101881cf8606f0552b134676ac"

usage() {
  cat <<'EOF'
Usage: scripts/backup/restore-drill.sh --backup <file.sql.gz.cms|.age> --private-key <keyfile> [options]
  --backup <path>       Encrypted backup file (.sql.gz.cms or .sql.gz.age)
  --private-key <path>  Private decryption key (OpenSSL PEM key or age identity file)
  --db-name <name>      Target schema name inside isolated drill container (default: large_lunch_restore_drill)
  --replay-sql <path>   Optional SQL script replaying post-backup deletions/revocations
  --image <ref>         Pinned MySQL 8.4 image (default: pinned mysql:8.4.13 digest)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup) BACKUP_FILE="$2"; shift 2 ;;
    --private-key) PRIVATE_KEY="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    --replay-sql) REPLAY_SQL="$2"; shift 2 ;;
    --image) MYSQL_IMAGE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -r "$BACKUP_FILE" ]] || { echo "ERROR: Unreadable backup file: $BACKUP_FILE" >&2; exit 2; }
[[ -r "$PRIVATE_KEY" ]] || { echo "ERROR: Unreadable private key: $PRIVATE_KEY" >&2; exit 2; }
[[ "$DB_NAME" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid db-name: $DB_NAME" >&2; exit 2; }
if [[ -n "$REPLAY_SQL" && ! -r "$REPLAY_SQL" ]]; then
  echo "ERROR: Unreadable replay SQL: $REPLAY_SQL" >&2; exit 2
fi

SHA_VERIFIED=false
if [[ -r "${BACKUP_FILE}.sha256" ]]; then
  DIR="$(dirname "$BACKUP_FILE")"
  if command -v sha256sum >/dev/null 2>&1; then
    (cd "$DIR" && sha256sum -c "$(basename "${BACKUP_FILE}.sha256")" >/dev/null)
  else
    (cd "$DIR" && shasum -a 256 -c "$(basename "${BACKUP_FILE}.sha256")" >/dev/null)
  fi
  SHA_VERIFIED=true
fi

START_TS="$(date +%s)"
CONTAINER="llm-restore-drill-$(openssl rand -hex 6)"
DRILL_PASS="$(openssl rand -hex 20)"

cleanup() {
  docker rm -f -v "$CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker run -d --name "$CONTAINER" \
  --network none \
  --security-opt no-new-privileges:true \
  -e "MYSQL_ROOT_PASSWORD=$DRILL_PASS" \
  -e "MYSQL_DATABASE=$DB_NAME" \
  "$MYSQL_IMAGE" \
  --character-set-server=utf8mb4 \
  --collation-server=utf8mb4_0900_ai_ci \
  --default-time-zone=+00:00 >/dev/null

READY=false
for _ in $(seq 1 60); do
  if docker exec "$CONTAINER" sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -e "SELECT 1" "$MYSQL_DATABASE"' >/dev/null 2>&1; then
    READY=true
    break
  fi
  sleep 1
done
[[ "$READY" == "true" ]] || { echo "ERROR: Isolated drill MySQL did not become ready" >&2; exit 1; }

# Stream decrypt -> gunzip -> mysql (never write plaintext SQL to host disk).
case "$BACKUP_FILE" in
  *.age)
    command -v age >/dev/null 2>&1 || { echo "ERROR: age CLI not found" >&2; exit 2; }
    age -d -i "$PRIVATE_KEY" "$BACKUP_FILE" \
      | gzip -dc \
      | docker exec -i "$CONTAINER" sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"'
    ;;
  *.cms)
    openssl cms -decrypt -binary -inform DER -inkey "$PRIVATE_KEY" -in "$BACKUP_FILE" \
      | gzip -dc \
      | docker exec -i "$CONTAINER" sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"'
    ;;
  *)
    echo "ERROR: Unrecognized encrypted backup extension: $BACKUP_FILE" >&2
    exit 2
    ;;
esac

REPLAY_APPLIED=false
if [[ -n "$REPLAY_SQL" ]]; then
  docker exec -i "$CONTAINER" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"' \
    < "$REPLAY_SQL"
  REPLAY_APPLIED=true
fi

mysql_q() {
  docker exec "$CONTAINER" sh -ec \
    "MYSQL_PWD=\"\$MYSQL_ROOT_PASSWORD\" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 -N -B \"\$MYSQL_DATABASE\" -e \"$1\""
}

FAILED_MIGRATIONS="$(mysql_q "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;")"
[[ "$FAILED_MIGRATIONS" == "0" ]] || { echo "ERROR: Failed Flyway migrations in restored DB: $FAILED_MIGRATIONS" >&2; exit 1; }

FLYWAY_VER="$(mysql_q "SELECT version FROM flyway_schema_history WHERE success = 1 ORDER BY installed_rank DESC LIMIT 1;")"
TABLE_COUNT="$(mysql_q "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_TYPE = 'BASE TABLE';")"
(( TABLE_COUNT >= 38 )) || { echo "ERROR: Expected >= 38 tables after restore, found $TABLE_COUNT" >&2; exit 1; }

ACTIVE_REL="$(mysql_q "SELECT COALESCE(active_release_id, 'NONE') FROM catalog_state WHERE state_id = 1;")"
CATALOG_REV="$(mysql_q "SELECT catalog_revision FROM catalog_state WHERE state_id = 1;")"
VENUES="$(mysql_q "SELECT COUNT(*) FROM catalog_venue;")"
OFFERS="$(mysql_q "SELECT COUNT(*) FROM catalog_offer;")"
USERS="$(mysql_q "SELECT COUNT(*) FROM users;")"
SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session;")"
AI_REQS="$(mysql_q "SELECT COUNT(*) FROM ai_request;")"

END_TS="$(date +%s)"
RTO_SECONDS=$(( END_TS - START_TS ))

cat <<EOF
{
  "status": "PASS",
  "backup_file": "$(basename "$BACKUP_FILE")",
  "sha256_verified": ${SHA_VERIFIED},
  "flyway_version": "${FLYWAY_VER}",
  "tables": ${TABLE_COUNT},
  "catalog_revision": ${CATALOG_REV},
  "active_release_id": "${ACTIVE_REL}",
  "counts": {
    "catalog_venue": ${VENUES},
    "catalog_offer": ${OFFERS},
    "users": ${USERS},
    "auth_session": ${SESSIONS},
    "ai_request": ${AI_REQS}
  },
  "replay_applied": ${REPLAY_APPLIED},
  "rto_seconds": ${RTO_SECONDS}
}
EOF

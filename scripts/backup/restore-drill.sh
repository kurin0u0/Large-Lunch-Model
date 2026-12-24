#!/usr/bin/env bash
# Isolated MySQL encrypted backup restore drill (spec docs/05-delivery/deployment-requirements.md §7.3 & §8).
# Decrypts and restores an encrypted backup into a completely isolated ephemeral MySQL container
# (zero host ports, --network none, tmpfs /var/lib/mysql, zero plaintext SQL on host disk),
# enforces .sha256 verification, checks Flyway V12 & 53 tables (and .meta.json counts if present),
# optionally replays post-backup deletion/revocation SQL with verification assertions, and reports RTO.
set -euo pipefail
umask 077

BACKUP_FILE=""
PRIVATE_KEY=""
DB_NAME="large_lunch_restore_drill"
REPLAY_SQL=""
REPLAY_VERIFY_SQL=""
EXPECTED_FLYWAY_VERSION="12"
MIN_TABLES="53"
TMPFS_SIZE="512m"
MYSQL_IMAGE="mysql:8.4.13@sha256:2eefa37102820b382a2655dd5f0d3c237dc9e7101881cf8606f0552b134676ac"

usage() {
  cat <<'EOF'
Usage: scripts/backup/restore-drill.sh --backup <file.sql.gz.cms|.age> --private-key <keyfile> [options]
  --backup <path>                   Encrypted backup file (.sql.gz.cms or .sql.gz.age); matching .sha256 is REQUIRED
  --private-key <path>              Private decryption key (OpenSSL PEM key or age identity file)
  --db-name <name>                  Target schema name inside isolated drill container (default: large_lunch_restore_drill)
  --replay-sql <path>               Optional SQL script replaying post-backup deletions/revocations
  --replay-verify-sql <path>        Optional SQL assertion returning 'OK' to verify post-replay state
  --expected-flyway-version <ver>   Minimum expected Flyway version (default: 12)
  --min-tables <count>              Minimum expected base table count (default: 53 = 52 business + flyway_schema_history)
  --tmpfs-size <size>               Bounded in-memory tmpfs size for MySQL datadir (default: 512m)
  --image <ref>                     Pinned MySQL 8.4 image (default: pinned mysql:8.4.13 digest)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup) BACKUP_FILE="$2"; shift 2 ;;
    --private-key) PRIVATE_KEY="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    --replay-sql) REPLAY_SQL="$2"; shift 2 ;;
    --replay-verify-sql) REPLAY_VERIFY_SQL="$2"; shift 2 ;;
    --expected-flyway-version) EXPECTED_FLYWAY_VERSION="$2"; shift 2 ;;
    --min-tables) MIN_TABLES="$2"; shift 2 ;;
    --tmpfs-size) TMPFS_SIZE="$2"; shift 2 ;;
    --image) MYSQL_IMAGE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -r "$BACKUP_FILE" ]] || { echo "ERROR: Unreadable backup file: $BACKUP_FILE" >&2; exit 2; }
[[ -r "$PRIVATE_KEY" ]] || { echo "ERROR: Unreadable private key: $PRIVATE_KEY" >&2; exit 2; }
[[ "$DB_NAME" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid db-name: $DB_NAME" >&2; exit 2; }
[[ "$EXPECTED_FLYWAY_VERSION" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid --expected-flyway-version: $EXPECTED_FLYWAY_VERSION" >&2; exit 2; }
[[ "$MIN_TABLES" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid --min-tables: $MIN_TABLES" >&2; exit 2; }
if [[ -n "$REPLAY_SQL" && ! -r "$REPLAY_SQL" ]]; then
  echo "ERROR: Unreadable replay SQL: $REPLAY_SQL" >&2; exit 2
fi
if [[ -n "$REPLAY_VERIFY_SQL" && ! -r "$REPLAY_VERIFY_SQL" ]]; then
  echo "ERROR: Unreadable replay verify SQL: $REPLAY_VERIFY_SQL" >&2; exit 2
fi

# Checksum file is mandatory (fail closed if missing or tampered).
[[ -r "${BACKUP_FILE}.sha256" ]] || {
  echo "ERROR: Missing required checksum file: ${BACKUP_FILE}.sha256" >&2
  exit 1
}
DIR="$(dirname "$BACKUP_FILE")"
if command -v sha256sum >/dev/null 2>&1; then
  (cd "$DIR" && sha256sum -c "$(basename "${BACKUP_FILE}.sha256")" >/dev/null)
else
  (cd "$DIR" && shasum -a 256 -c "$(basename "${BACKUP_FILE}.sha256")" >/dev/null)
fi
SHA_VERIFIED=true

START_TS="$(date +%s)"
CONTAINER="llm-restore-drill-$(openssl rand -hex 6)"
DRILL_PASS="$(openssl rand -hex 20)"

cleanup() {
  docker rm -f -v "$CONTAINER" >/dev/null 2>&1 || true
  if docker inspect "$CONTAINER" >/dev/null 2>&1; then
    echo "WARNING: Failed to remove ephemeral restore container $CONTAINER" >&2
  fi
}
trap cleanup EXIT

# Pass MYSQL_ROOT_PASSWORD via env-var name only (never exposed on docker CLI argv),
# and keep restored MySQL datadir inside bounded in-memory tmpfs (zero host disk persistence).
MYSQL_ROOT_PASSWORD="$DRILL_PASS" MYSQL_DATABASE="$DB_NAME" \
  docker run -d --name "$CONTAINER" \
  --network none \
  --security-opt no-new-privileges:true \
  --tmpfs "/var/lib/mysql:rw,size=${TMPFS_SIZE}" \
  -e MYSQL_ROOT_PASSWORD \
  -e MYSQL_DATABASE \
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

mysql_q() {
  docker exec -e "Q_SQL=$1" "$CONTAINER" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 -N -B "$MYSQL_DATABASE" -e "$Q_SQL"'
}

FAILED_MIGRATIONS="$(mysql_q "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;")"
[[ "$FAILED_MIGRATIONS" == "0" ]] || { echo "ERROR: Failed Flyway migrations in restored DB: $FAILED_MIGRATIONS" >&2; exit 1; }

FLYWAY_VER="$(mysql_q "SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE');")"
if ! [[ "$FLYWAY_VER" =~ ^[0-9]+$ ]] || (( FLYWAY_VER < EXPECTED_FLYWAY_VERSION )); then
  echo "ERROR: Expected Flyway version >= ${EXPECTED_FLYWAY_VERSION}, found '${FLYWAY_VER}'" >&2
  exit 1
fi

TABLE_COUNT="$(mysql_q "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_TYPE = 'BASE TABLE';")"
(( TABLE_COUNT >= MIN_TABLES )) || { echo "ERROR: Expected >= ${MIN_TABLES} tables after restore, found $TABLE_COUNT" >&2; exit 1; }

REQUIRED_TABLES="flyway_schema_history catalog_state catalog_release catalog_venue catalog_offer source_policy users auth_session ai_request security_audit catalog_audit ai_reconciliation"
for tbl in $REQUIRED_TABLES; do
  exists="$(mysql_q "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_NAME = '${tbl}';")"
  [[ "$exists" == "1" ]] || { echo "ERROR: Required table missing after restore: $tbl" >&2; exit 1; }
done

ACTIVE_REL="$(mysql_q "SELECT COALESCE(active_release_id, 'NONE') FROM catalog_state WHERE state_id = 1;")"
CATALOG_REV="$(mysql_q "SELECT catalog_revision FROM catalog_state WHERE state_id = 1;")"
VENUES="$(mysql_q "SELECT COUNT(*) FROM catalog_venue;")"
OFFERS="$(mysql_q "SELECT COUNT(*) FROM catalog_offer;")"
POLICIES="$(mysql_q "SELECT COUNT(*) FROM source_policy;")"
USERS="$(mysql_q "SELECT COUNT(*) FROM users;")"
SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session;")"
AI_REQS="$(mysql_q "SELECT COUNT(*) FROM ai_request;")"

# Compare pre-replay restored state against companion .meta.json manifest when present.
# Only snapshot-stable fields (Flyway version, table count, catalog state, published catalog/policy counts)
# are exact-checked; volatile transactional tables (users, auth_session, ai_request) are recorded in
# observed_counts for visibility only because live writes can occur between the pre-dump query and mysqldump.
META_VERIFIED=false
if [[ -r "${BACKUP_FILE}.meta.json" ]]; then
  python3 - "${BACKUP_FILE}.meta.json" "$FLYWAY_VER" "$TABLE_COUNT" "$ACTIVE_REL" "$CATALOG_REV" "$VENUES" "$OFFERS" "$POLICIES" <<'INNER_PY'
import json, sys
meta_path, fw, tables, rel, rev, venues, offers, policies = sys.argv[1:]
meta = json.loads(open(meta_path, encoding="utf-8").read())
stable = meta.get("stable_counts") or meta.get("counts") or {}
expected = {
    "flyway_version": str(meta["flyway_version"]),
    "tables": int(meta["tables"]),
    "active_release_id": str(meta["active_release_id"]),
    "catalog_revision": int(meta["catalog_revision"]),
    "catalog_venue": int(stable["catalog_venue"]),
    "catalog_offer": int(stable["catalog_offer"]),
    "source_policy": int(stable["source_policy"]),
}
actual = {
    "flyway_version": fw,
    "tables": int(tables),
    "active_release_id": rel,
    "catalog_revision": int(rev),
    "catalog_venue": int(venues),
    "catalog_offer": int(offers),
    "source_policy": int(policies),
}
mismatches = {k: (expected[k], actual[k]) for k in expected if expected[k] != actual[k]}
if mismatches:
    print(f"ERROR: Restored DB state does not match backup manifest stable fields: {mismatches}", file=sys.stderr)
    sys.exit(1)
INNER_PY
  META_VERIFIED=true
fi

REPLAY_APPLIED=false
REPLAY_VERIFIED=false
if [[ -n "$REPLAY_SQL" ]]; then
  docker exec -i "$CONTAINER" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"' \
    < "$REPLAY_SQL"
  REPLAY_APPLIED=true
  if [[ -n "$REPLAY_VERIFY_SQL" ]]; then
    verify_out="$(docker exec -i "$CONTAINER" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 -N -B "$MYSQL_DATABASE"' \
      < "$REPLAY_VERIFY_SQL")"
    if [[ "$verify_out" != "OK" && "$verify_out" != "1" ]]; then
      echo "ERROR: Post-replay verification assertion failed (got: '$verify_out')" >&2
      exit 1
    fi
    REPLAY_VERIFIED=true
  fi
fi

REVOKED_SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session WHERE revoked_at IS NOT NULL;")"
ACTIVE_SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session WHERE revoked_at IS NULL;")"

END_TS="$(date +%s)"
RTO_SECONDS=$(( END_TS - START_TS ))

cat <<EOF
{
  "status": "PASS",
  "backup_file": "$(basename "$BACKUP_FILE")",
  "sha256_verified": ${SHA_VERIFIED},
  "meta_verified": ${META_VERIFIED},
  "tmpfs_datadir": true,
  "flyway_version": "${FLYWAY_VER}",
  "tables": ${TABLE_COUNT},
  "catalog_revision": ${CATALOG_REV},
  "active_release_id": "${ACTIVE_REL}",
  "counts": {
    "catalog_venue": ${VENUES},
    "catalog_offer": ${OFFERS},
    "source_policy": ${POLICIES},
    "users": ${USERS},
    "auth_session": ${SESSIONS},
    "revoked_sessions": ${REVOKED_SESSIONS},
    "active_sessions": ${ACTIVE_SESSIONS},
    "ai_request": ${AI_REQS}
  },
  "replay_applied": ${REPLAY_APPLIED},
  "replay_verified": ${REPLAY_VERIFIED},
  "rto_seconds": ${RTO_SECONDS}
}
EOF

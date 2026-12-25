#!/usr/bin/env bash
# Isolated MySQL encrypted backup restore drill (spec docs/05-delivery/deployment-requirements.md §7.3 & §8).
# Decrypts and restores an encrypted backup into a completely isolated ephemeral MySQL container
# (zero host ports, --network none, tmpfs /var/lib/mysql, zero plaintext SQL on host disk),
# strictly binds target archive -> .sha256 -> .meta.json (hash + filename), requires manifest_version=2 by default,
# checks Flyway V12 (via shared deploy/sql/flyway-latest-version.sql), >= 53 tables, active release (with JSON null
# when active_release_id IS NULL), source_policy_digest, and referential/auth/catalog/ledger integrity,
# requires paired --replay-verify-sql whenever --replay-sql is passed, and reports RTO.
#
# Also supports a CI/test-only direct MySQL mode (--verify-existing-db, enabled ONLY when
# RESTORE_DRILL_DIRECT_MYSQL_HOST is explicitly set; password passed strictly via MYSQL_PWD) so CI executes
# the EXACT same integrity SQL and manifest comparison logic against a real MySQL 8.4 schema.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FLYWAY_SQL_FILE="$REPO_ROOT/deploy/sql/flyway-latest-version.sql"

BACKUP_FILE=""
PRIVATE_KEY=""
DB_NAME="large_lunch_restore_drill"
EXPECTED_SOURCE_DB=""
REPLAY_SQL=""
REPLAY_VERIFY_SQL=""
EXPECTED_FLYWAY_VERSION="12"
MIN_TABLES="53"
TMPFS_SIZE="512m"
ALLOW_LEGACY_NO_META=false
ALLOW_LEGACY_MANIFEST=false
REQUIRE_CONSISTENT_SNAPSHOT=false
VERIFY_EXISTING_DB=false
CI_TEST_MODE=false
DIRECT_META_FILE=""
MYSQL_IMAGE="mysql:8.4.13@sha256:2eefa37102820b382a2655dd5f0d3c237dc9e7101881cf8606f0552b134676ac"

usage() {
  cat <<'EOF'
Usage: scripts/backup/restore-drill.sh --backup <file.sql.gz.cms|.age> --private-key <keyfile> [options]
       RESTORE_DRILL_DIRECT_MYSQL_HOST=<host> MYSQL_PWD=<pw> scripts/backup/restore-drill.sh --verify-existing-db --db-name <db> [--meta-file <path>]
  --backup <path>                   Encrypted backup file (.sql.gz.cms or .sql.gz.age); matching .sha256 and .meta.json are REQUIRED
  --private-key <path>              Private decryption key (OpenSSL PEM key or age identity file)
  --db-name <name>                  Target schema name inside isolated drill container or direct DB (default: large_lunch_restore_drill)
  --expected-source-db <name>       Expected manifest source database name in isolated restore mode
  --replay-sql <path>               Optional SQL script replaying post-backup deletions/revocations (REQUIRES --replay-verify-sql)
  --replay-verify-sql <path>        SQL assertion returning 'OK' to verify post-replay state (paired with --replay-sql)
  --expected-flyway-version <ver>   Minimum expected Flyway version (default: 12)
  --min-tables <count>              Minimum expected base table count (default: 53 = 52 business + flyway_schema_history)
  --tmpfs-size <size>               Bounded in-memory tmpfs size for MySQL datadir (default: 512m)
  --require-consistent-snapshot     Fail if manifest reports catalog_snapshot_consistent=false
  --allow-legacy-manifest           Allow restoring a legacy v1 (unversioned) .meta.json manifest (degraded verification)
  --allow-legacy-no-meta            Allow restoring a legacy pre-manifest backup without .meta.json (degraded verification)
  --verify-existing-db              CI/test-only: run read-only integrity SQL (and optional --meta-file check) on an existing DB (requires --ci-test-mode and RESTORE_DRILL_DIRECT_MYSQL_HOST; disallows --replay-sql/--replay-verify-sql)
  --ci-test-mode                    CI/test-only: explicitly authorize RESTORE_DRILL_DIRECT_MYSQL_* and --verify-existing-db
  --meta-file <path>                Manifest path to verify in --verify-existing-db mode
  --image <ref>                     Pinned MySQL 8.4 image (default: pinned mysql:8.4.13 digest)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup) BACKUP_FILE="$2"; shift 2 ;;
    --private-key) PRIVATE_KEY="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    --expected-source-db) EXPECTED_SOURCE_DB="$2"; shift 2 ;;
    --replay-sql) REPLAY_SQL="$2"; shift 2 ;;
    --replay-verify-sql) REPLAY_VERIFY_SQL="$2"; shift 2 ;;
    --expected-flyway-version) EXPECTED_FLYWAY_VERSION="$2"; shift 2 ;;
    --min-tables) MIN_TABLES="$2"; shift 2 ;;
    --tmpfs-size) TMPFS_SIZE="$2"; shift 2 ;;
    --require-consistent-snapshot) REQUIRE_CONSISTENT_SNAPSHOT=true; shift ;;
    --allow-legacy-manifest) ALLOW_LEGACY_MANIFEST=true; shift ;;
    --allow-legacy-no-meta) ALLOW_LEGACY_NO_META=true; shift ;;
    --verify-existing-db) VERIFY_EXISTING_DB=true; shift ;;
    --ci-test-mode) CI_TEST_MODE=true; shift ;;
    --meta-file) DIRECT_META_FILE="$2"; shift 2 ;;
    --image) MYSQL_IMAGE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -r "$FLYWAY_SQL_FILE" ]] || { echo "ERROR: Missing readable Flyway SQL file: $FLYWAY_SQL_FILE" >&2; exit 2; }
FLYWAY_VERSION_SQL="$(tr -d '\n' < "$FLYWAY_SQL_FILE")"
[[ -n "$FLYWAY_VERSION_SQL" ]] || { echo "ERROR: Empty Flyway SQL file: $FLYWAY_SQL_FILE" >&2; exit 2; }

# Reject any test-only environment variables or --verify-existing-db unless --ci-test-mode is explicitly passed (astra-R4-P1-3).
while IFS= read -r _var; do
  case "$_var" in
    RESTORE_DRILL_DIRECT_MYSQL_*)
      if [[ -n "${!_var:-}" && "$CI_TEST_MODE" != "true" ]]; then
        echo "ERROR: Test-only environment variable '${_var}' requires explicit --ci-test-mode flag." >&2
        exit 2
      fi
      ;;
  esac
done < <(compgen -e)
if [[ "$VERIFY_EXISTING_DB" == "true" && "$CI_TEST_MODE" != "true" ]]; then
  echo "ERROR: --verify-existing-db is CI/test-only and requires explicit --ci-test-mode flag." >&2
  exit 2
fi

[[ "$DB_NAME" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid db-name: $DB_NAME" >&2; exit 2; }
if [[ -n "$EXPECTED_SOURCE_DB" && ! "$EXPECTED_SOURCE_DB" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]]; then
  echo "ERROR: Invalid --expected-source-db: $EXPECTED_SOURCE_DB" >&2
  exit 2
fi
[[ "$EXPECTED_FLYWAY_VERSION" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid --expected-flyway-version: $EXPECTED_FLYWAY_VERSION" >&2; exit 2; }
[[ "$MIN_TABLES" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid --min-tables: $MIN_TABLES" >&2; exit 2; }

DIRECT_MYSQL_HOST="${RESTORE_DRILL_DIRECT_MYSQL_HOST:-}"
DIRECT_MYSQL_PORT="${RESTORE_DRILL_DIRECT_MYSQL_PORT:-}"
DIRECT_MYSQL_USER="${RESTORE_DRILL_DIRECT_MYSQL_USER:-root}"
DIRECT_MYSQL_MODE=false

if [[ -n "$DIRECT_MYSQL_HOST" || -n "$DIRECT_MYSQL_PORT" || "$VERIFY_EXISTING_DB" == "true" ]]; then
  if [[ -n "$REPLAY_SQL" || -n "$REPLAY_VERIFY_SQL" ]]; then
    echo "ERROR: --replay-sql and --replay-verify-sql are forbidden in --verify-existing-db direct MySQL mode (read-only verification only)." >&2
    exit 2
  fi
  [[ -n "$DIRECT_MYSQL_HOST" && "$VERIFY_EXISTING_DB" == "true" ]] || {
    echo "ERROR: --verify-existing-db and RESTORE_DRILL_DIRECT_MYSQL_HOST must be set together for direct MySQL test mode." >&2
    exit 2
  }
  DIRECT_MYSQL_PORT="${DIRECT_MYSQL_PORT:-3306}"
  [[ "$DIRECT_MYSQL_HOST" =~ ^[A-Za-z0-9.:-]+$ ]] || { echo "ERROR: Invalid RESTORE_DRILL_DIRECT_MYSQL_HOST" >&2; exit 2; }
  [[ "$DIRECT_MYSQL_PORT" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid RESTORE_DRILL_DIRECT_MYSQL_PORT" >&2; exit 2; }
  command -v mysql >/dev/null 2>&1 || { echo "ERROR: Host mysql client is required for direct MySQL mode." >&2; exit 2; }
  DIRECT_MYSQL_MODE=true
  echo "NOTICE: Direct MySQL mode enabled (CI/test only; target=${DIRECT_MYSQL_HOST}:${DIRECT_MYSQL_PORT}/${DB_NAME}); verifying already-loaded database." >&2
fi

if [[ -n "$REPLAY_SQL" && -z "$REPLAY_VERIFY_SQL" ]]; then
  echo "ERROR: --replay-sql requires --replay-verify-sql so post-replay revocation/retention state is explicitly verified." >&2
  exit 2
fi
if [[ -n "$REPLAY_VERIFY_SQL" && -z "$REPLAY_SQL" ]]; then
  echo "ERROR: --replay-verify-sql requires --replay-sql." >&2
  exit 2
fi
if [[ -n "$REPLAY_SQL" && ! -r "$REPLAY_SQL" ]]; then
  echo "ERROR: Unreadable replay SQL: $REPLAY_SQL" >&2; exit 2
fi
if [[ -n "$REPLAY_VERIFY_SQL" && ! -r "$REPLAY_VERIFY_SQL" ]]; then
  echo "ERROR: Unreadable replay verify SQL: $REPLAY_VERIFY_SQL" >&2; exit 2
fi

START_TS="$(date +%s)"
SHA_VERIFIED=false
ACTUAL_SHA=""
META_FILE=""
BACKUP_BASENAME=""
TMPFS_DATADIR=false
CONTAINER=""

if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
  if [[ -n "$DIRECT_META_FILE" ]]; then
    [[ -r "$DIRECT_META_FILE" ]] || { echo "ERROR: Unreadable --meta-file: $DIRECT_META_FILE" >&2; exit 2; }
    META_FILE="$DIRECT_META_FILE"
    BACKUP_BASENAME="direct-db:${DB_NAME}"
  else
    if [[ "$REQUIRE_CONSISTENT_SNAPSHOT" == "true" ]]; then
      echo "ERROR: --require-consistent-snapshot requires --meta-file in --verify-existing-db mode (cannot prove snapshot consistency without manifest)." >&2
      exit 2
    fi
    BACKUP_BASENAME="direct-db:${DB_NAME}"
  fi
else
  [[ -r "$BACKUP_FILE" ]] || { echo "ERROR: Unreadable backup file: $BACKUP_FILE" >&2; exit 2; }
  [[ -r "$PRIVATE_KEY" ]] || { echo "ERROR: Unreadable private key: $PRIVATE_KEY" >&2; exit 2; }

  # Checksum file is mandatory and MUST be strictly bound to the exact target archive filename and computed SHA-256.
  [[ -r "${BACKUP_FILE}.sha256" ]] || {
    echo "ERROR: Missing required checksum file: ${BACKUP_FILE}.sha256" >&2
    exit 1
  }

  META_FILE="${BACKUP_FILE}.meta.json"
  if [[ ! -r "$META_FILE" ]]; then
    if [[ "$REQUIRE_CONSISTENT_SNAPSHOT" == "true" ]]; then
      echo "ERROR: --require-consistent-snapshot cannot be satisfied without a readable manifest (${META_FILE})." >&2
      exit 1
    fi
    if [[ "$ALLOW_LEGACY_NO_META" != "true" ]]; then
      echo "ERROR: Missing required backup manifest: ${META_FILE} (pass --allow-legacy-no-meta only for legacy archives)." >&2
      exit 1
    fi
  fi

  BACKUP_BASENAME="$(basename "$BACKUP_FILE")"
  ACTUAL_SHA="$(python3 - "$BACKUP_FILE" "${BACKUP_FILE}.sha256" "$META_FILE" "$ALLOW_LEGACY_NO_META" <<'INNER_PY'
import hashlib, json, os, re, sys

backup_path, sha_path, meta_path, allow_no_meta = sys.argv[1:5]
expected_name = os.path.basename(backup_path)

lines = [ln for ln in open(sha_path, encoding="utf-8").read().splitlines() if ln.strip()]
if len(lines) != 1:
    sys.exit(f"ERROR: Checksum file {sha_path} must contain exactly 1 entry for {expected_name} (found {len(lines)}).")
m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", lines[0])
if not m:
    sys.exit(f"ERROR: Malformed checksum entry in {sha_path}.")
listed_sha, listed_name = m.group(1).lower(), m.group(2)
if listed_name != expected_name:
    sys.exit(f"ERROR: Checksum file {sha_path} targets '{listed_name}', not '{expected_name}'.")

h = hashlib.sha256()
with open(backup_path, "rb") as fh:
    for chunk in iter(lambda: fh.read(1048576), b""):
        h.update(chunk)
actual_sha = h.hexdigest().lower()
if actual_sha != listed_sha:
    sys.exit(f"ERROR: SHA-256 mismatch for {expected_name} (expected {listed_sha}, actual {actual_sha}).")

if os.path.isfile(meta_path):
    meta = json.loads(open(meta_path, encoding="utf-8").read())
    if meta.get("archive") != expected_name:
        sys.exit(f"ERROR: Manifest {meta_path} archive '{meta.get('archive')}' does not match '{expected_name}'.")
    if str(meta.get("sha256", "")).lower() != actual_sha:
        sys.exit(f"ERROR: Manifest {meta_path} sha256 does not match actual archive hash {actual_sha}.")
elif allow_no_meta != "true":
    sys.exit(f"ERROR: Missing required manifest {meta_path}.")

print(actual_sha)
INNER_PY
)"
  SHA_VERIFIED=true
  TMPFS_DATADIR=true

  CONTAINER="llm-restore-drill-$(openssl rand -hex 6)"
  DRILL_PASS="$(openssl rand -hex 20)"

  cleanup() {
    if [[ -n "$CONTAINER" ]]; then
      docker rm -f -v "$CONTAINER" >/dev/null 2>&1 || true
      if docker inspect "$CONTAINER" >/dev/null 2>&1; then
        echo "WARNING: Failed to remove ephemeral restore container $CONTAINER" >&2
      fi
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
fi

mysql_q() {
  if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
    mysql --protocol=TCP -h "$DIRECT_MYSQL_HOST" -P "$DIRECT_MYSQL_PORT" -u "$DIRECT_MYSQL_USER" --default-character-set=utf8mb4 -N -B "$DB_NAME" -e "$1"
  else
    docker exec -e "Q_SQL=$1" "$CONTAINER" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 -N -B "$MYSQL_DATABASE" -e "$Q_SQL"'
  fi
}

FAILED_MIGRATIONS="$(mysql_q "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;")"
[[ "$FAILED_MIGRATIONS" == "0" ]] || { echo "ERROR: Failed Flyway migrations in restored DB: $FAILED_MIGRATIONS" >&2; exit 1; }

FLYWAY_VER="$(mysql_q "${FLYWAY_VERSION_SQL};")"
if ! [[ "$FLYWAY_VER" =~ ^[0-9]+$ ]] || (( FLYWAY_VER < EXPECTED_FLYWAY_VERSION )); then
  echo "ERROR: Expected Flyway version >= ${EXPECTED_FLYWAY_VERSION}, found '${FLYWAY_VER}'" >&2
  exit 1
fi

TABLE_COUNT="$(mysql_q "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_TYPE = 'BASE TABLE';")"
(( TABLE_COUNT >= MIN_TABLES )) || { echo "ERROR: Expected >= ${MIN_TABLES} tables after restore, found $TABLE_COUNT" >&2; exit 1; }

REQUIRED_TABLES="flyway_schema_history catalog_state catalog_release catalog_venue catalog_offer source_policy users auth_session ai_request security_audit catalog_audit ai_reconciliation admission_gate ai_cleanup_gate"
for tbl in $REQUIRED_TABLES; do
  exists="$(mysql_q "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_NAME = '${tbl}';")"
  [[ "$exists" == "1" ]] || { echo "ERROR: Required table missing after restore: $tbl" >&2; exit 1; }
done

# Verify gate seed rows and structural/referential/auth/catalog/ledger query paths on restored DB.
[[ "$(mysql_q "SELECT COUNT(*) FROM admission_gate WHERE gate_id = 1;")" == "1" ]] || { echo "ERROR: admission_gate seed row missing after restore" >&2; exit 1; }
[[ "$(mysql_q "SELECT COUNT(*) FROM ai_cleanup_gate WHERE gate_id = 1;")" == "1" ]] || { echo "ERROR: ai_cleanup_gate seed row missing after restore" >&2; exit 1; }
[[ "$(mysql_q "SELECT COUNT(*) FROM catalog_state WHERE state_id = 1;")" == "1" ]] || { echo "ERROR: catalog_state seed row missing after restore" >&2; exit 1; }

ORPHAN_CHECK="$(mysql_q "SELECT
  (SELECT COUNT(*) FROM auth_session s LEFT JOIN users u ON u.id = s.user_id WHERE u.id IS NULL),
  (SELECT COUNT(*) FROM user_role r LEFT JOIN users u ON u.id = r.user_id WHERE u.id IS NULL),
  (SELECT COUNT(*) FROM catalog_offer o LEFT JOIN catalog_venue v ON v.release_id = o.release_id AND v.restaurant_id = o.restaurant_id WHERE v.restaurant_id IS NULL),
  (SELECT COUNT(*) FROM ai_request a LEFT JOIN users u ON u.id = a.user_id WHERE u.id IS NULL),
  (SELECT COUNT(*) FROM ai_reconciliation rec LEFT JOIN ai_request a ON a.id = rec.request_id WHERE a.id IS NULL),
  (SELECT COUNT(*) FROM ai_reconciliation WHERE input_tokens < 0 OR output_tokens < 0);")"
read -r orph_sess orph_role orph_offer orph_aireq orph_recon neg_recon <<< "$ORPHAN_CHECK"
if [[ "$orph_sess" != "0" || "$orph_role" != "0" || "$orph_offer" != "0" || "$orph_aireq" != "0" || "$orph_recon" != "0" || "$neg_recon" != "0" ]]; then
  echo "ERROR: Restored DB referential/ledger integrity check failed (orphans: sess=$orph_sess role=$orph_role offer=$orph_offer aireq=$orph_aireq recon=$orph_recon neg_recon=$neg_recon)." >&2
  exit 1
fi

# Exercise read query paths (auth login/session lookup, published catalog join with source_policy, ledger summary).
mysql_q "SELECT COUNT(*) FROM users u LEFT JOIN user_role r ON r.user_id = u.id LEFT JOIN auth_session s ON s.user_id = u.id AND s.revoked_at IS NULL;" >/dev/null
mysql_q "SELECT COUNT(*) FROM catalog_offer o JOIN catalog_venue v ON v.release_id = o.release_id AND v.restaurant_id = o.restaurant_id JOIN source_policy p ON p.channel = o.channel;" >/dev/null
mysql_q "SELECT COUNT(*) FROM ai_request WHERE state IN ('PENDING','ADMITTED','RUNNING','COMPLETED','CANCELLED','FAILED');" >/dev/null

# Read active_release_id with an explicit IS NULL indicator so a valid release_id='NONE' never collides with SQL NULL.
ACTIVE_STATE_ROW="$(mysql_q "SELECT CASE WHEN active_release_id IS NULL THEN 1 ELSE 0 END, COALESCE(active_release_id, ''), catalog_revision FROM catalog_state WHERE state_id = 1;")"
ACTIVE_REL_IS_NULL="$(printf '%s\n' "$ACTIVE_STATE_ROW" | awk -F'\t' '{print $1}')"
ACTIVE_REL="$(printf '%s\n' "$ACTIVE_STATE_ROW" | awk -F'\t' '{print $2}')"
CATALOG_REV="$(printf '%s\n' "$ACTIVE_STATE_ROW" | awk -F'\t' '{print $3}')"
[[ "$ACTIVE_REL_IS_NULL" == "0" || "$ACTIVE_REL_IS_NULL" == "1" ]] || { echo "ERROR: Invalid active_release_id NULL flag: '$ACTIVE_REL_IS_NULL'" >&2; exit 1; }

VENUES="$(mysql_q "SELECT COUNT(*) FROM catalog_venue;")"
OFFERS="$(mysql_q "SELECT COUNT(*) FROM catalog_offer;")"
POLICIES="$(mysql_q "SELECT COUNT(*) FROM source_policy;")"
USERS="$(mysql_q "SELECT COUNT(*) FROM users;")"
SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session;")"
AI_REQS="$(mysql_q "SELECT COUNT(*) FROM ai_request;")"

ACTIVE_REL_ROW=""
if [[ "$ACTIVE_REL_IS_NULL" == "0" ]]; then
  ACTIVE_REL_ESC="$(printf '%s' "$ACTIVE_REL" | sed "s/'/''/g")"
  ACTIVE_REL_ROW="$(mysql_q "SELECT r.status, COALESCE(r.snapshot_hash,''), COALESCE(r.manifest_hash,''), r.expected_restaurants, r.expected_offers, (SELECT COUNT(*) FROM catalog_venue v WHERE v.release_id = r.release_id), (SELECT COUNT(*) FROM catalog_offer o WHERE o.release_id = r.release_id) FROM catalog_release r WHERE r.release_id = '${ACTIVE_REL_ESC}';")"
  [[ -n "$ACTIVE_REL_ROW" ]] || { echo "ERROR: Restored active_release_id '${ACTIVE_REL}' missing from catalog_release." >&2; exit 1; }
  ar_status="$(printf '%s\n' "$ACTIVE_REL_ROW" | awk -F'\t' '{print $1}')"
  ar_exp_v="$(printf '%s\n' "$ACTIVE_REL_ROW" | awk -F'\t' '{print $4}')"
  ar_exp_o="$(printf '%s\n' "$ACTIVE_REL_ROW" | awk -F'\t' '{print $5}')"
  ar_act_v="$(printf '%s\n' "$ACTIVE_REL_ROW" | awk -F'\t' '{print $6}')"
  ar_act_o="$(printf '%s\n' "$ACTIVE_REL_ROW" | awk -F'\t' '{print $7}')"
  [[ "$ar_status" == "PUBLISHED" ]] || { echo "ERROR: Restored active release '${ACTIVE_REL}' status is '${ar_status}' (expected PUBLISHED)." >&2; exit 1; }
  [[ "$ar_act_v" == "$ar_exp_v" && "$ar_act_o" == "$ar_exp_o" ]] || {
    echo "ERROR: Restored active release '${ACTIVE_REL}' count mismatch (venues ${ar_act_v}/${ar_exp_v}, offers ${ar_act_o}/${ar_exp_o})." >&2
    exit 1
  }
fi

POLICY_ROWS="$(mysql_q "SELECT channel, storage_allowed, display_allowed, llm_processing_allowed, COALESCE(DATE_FORMAT(expires_at, '%Y-%m-%dT%H:%i:%s.%f'), 'NULL'), COALESCE(evidence_ref, ''), revision FROM source_policy ORDER BY channel ASC;")"
POLICY_DIGEST="$(POLICY_ROWS="$POLICY_ROWS" EXPECTED_POLICIES="$POLICIES" python3 - <<'INNER_PY'
import hashlib, os, sys
lines = [l.strip() for l in os.environ.get("POLICY_ROWS", "").splitlines() if l.strip()]
expected = int(os.environ["EXPECTED_POLICIES"])
if len(lines) != expected:
    sys.exit(f"ERROR: source_policy row count mismatch on restored DB (fetched={len(lines)}, COUNT(*)={expected}).")
print(hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest())
INNER_PY
)"

# Compare pre-replay restored state against companion .meta.json manifest (manifest_version=2 mandatory by default).
META_VERIFIED=false
CATALOG_SNAPSHOT_CONSISTENT=false
MANIFEST_VERSION_JSON="null"
VERIFICATION_LEVEL="degraded_no_meta"
if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
  VERIFICATION_LEVEL="db_only_no_meta"
fi

if [[ -n "$META_FILE" && -r "$META_FILE" ]]; then
  verify_result="$(ACTIVE_REL_ROW="$ACTIVE_REL_ROW" ACTIVE_REL_IS_NULL="$ACTIVE_REL_IS_NULL" ACTIVE_REL="$ACTIVE_REL" \
    python3 - "$META_FILE" "$ACTUAL_SHA" "$BACKUP_BASENAME" "$FLYWAY_VER" "$TABLE_COUNT" "$CATALOG_REV" "$VENUES" "$OFFERS" "$POLICIES" "$POLICY_DIGEST" "$REQUIRE_CONSISTENT_SNAPSHOT" "$ALLOW_LEGACY_MANIFEST" "$DIRECT_MYSQL_MODE" "$DB_NAME" "$EXPECTED_SOURCE_DB" <<'INNER_PY'
import json, os, re, sys

(
    meta_path, actual_sha, base_name, fw, tables, rev,
    venues, offers, policies, policy_digest, req_consistent_str, allow_legacy_str,
    direct_mode_str, target_db_name, expected_source_db,
) = sys.argv[1:16]
req_consistent = req_consistent_str == "true"
allow_legacy = allow_legacy_str == "true"
direct_mode = direct_mode_str == "true"
active_is_null = os.environ["ACTIVE_REL_IS_NULL"] == "1"
actual_active_rel = None if active_is_null else os.environ["ACTIVE_REL"]

ARCHIVE_RE = re.compile(r"^[A-Za-z0-9._-]+\.sql\.gz\.(age|cms)$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
DB_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")

def is_strict_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)

meta = json.loads(open(meta_path, encoding="utf-8").read())
if not isinstance(meta, dict):
    sys.exit("ERROR: Manifest root must be a JSON object")

# Always validate archive and sha256 types & strict formats even in direct mode (astra-R4-P2-9).
meta_archive = meta.get("archive")
if not isinstance(meta_archive, str) or not ARCHIVE_RE.match(meta_archive):
    sys.exit(f"ERROR: Manifest archive must be a valid encrypted backup filename (got {meta_archive!r})")
meta_sha = meta.get("sha256")
if not isinstance(meta_sha, str) or not SHA256_RE.match(meta_sha):
    sys.exit(f"ERROR: Manifest sha256 must be a 64-char hex digest (got {meta_sha!r})")

if not direct_mode:
    if meta_archive != base_name:
        sys.exit(f"ERROR: Manifest archive mismatch: {meta_archive} != {base_name}")
    if meta_sha.lower() != actual_sha.lower():
        sys.exit("ERROR: Manifest sha256 mismatch")

if meta.get("empty_db_mode") is True:
    sys.exit("ERROR: Backup manifest indicates empty_db_mode=true; cannot verify migrated database restore.")

mver = meta.get("manifest_version")
if mver is None:
    if not allow_legacy:
        sys.exit("ERROR: Manifest is missing required 'manifest_version' (pass --allow-legacy-manifest only for legacy v1 archives).")
    manifest_ver = 1
elif is_strict_int(mver) and mver == 2:
    manifest_ver = 2
else:
    sys.exit(f"ERROR: Unsupported manifest_version: {mver!r} (expected 2).")

# Validate manifest database type, format, and expected identity (astra-R4-P2-10).
if manifest_ver == 2 or "database" in meta:
    meta_db = meta.get("database")
    if not isinstance(meta_db, str) or not DB_IDENT_RE.match(meta_db):
        sys.exit(f"ERROR: Manifest database must be a valid MySQL schema identifier string (got {meta_db!r})")
    if direct_mode:
        if meta_db != target_db_name:
            sys.exit(f"ERROR: Manifest database mismatch in direct mode (manifest={meta_db!r}, target={target_db_name!r})")
    if expected_source_db and meta_db != expected_source_db:
        sys.exit(f"ERROR: Manifest database mismatch against --expected-source-db (manifest={meta_db!r}, expected={expected_source_db!r})")

if manifest_ver == 2:
    required_v2 = (
        "manifest_version", "archive", "sha256", "database", "empty_db_mode",
        "flyway_version", "tables", "catalog_snapshot_consistent",
        "active_release_id", "catalog_revision", "active_release",
        "source_policy_digest", "stable_counts", "observed_counts",
    )
    missing_fields = [k for k in required_v2 if k not in meta]
    if missing_fields:
        sys.exit(f"ERROR: Manifest v2 missing required field(s): {missing_fields}")
    if meta["empty_db_mode"] is not False:
        sys.exit(f"ERROR: Manifest v2 empty_db_mode must be boolean false for migrated backups (got {meta['empty_db_mode']!r})")
    if not isinstance(meta["catalog_snapshot_consistent"], bool):
        sys.exit("ERROR: Manifest v2 catalog_snapshot_consistent must be a boolean")
    if not isinstance(meta["flyway_version"], str) or not meta["flyway_version"].isdigit():
        sys.exit("ERROR: Manifest v2 flyway_version must be a numeric string")
    if not is_strict_int(meta["tables"]) or meta["tables"] <= 0:
        sys.exit("ERROR: Manifest v2 tables must be a positive integer")
    if not is_strict_int(meta["catalog_revision"]):
        sys.exit("ERROR: Manifest v2 catalog_revision must be an integer")
    if not isinstance(meta["source_policy_digest"], str) or not re.fullmatch(r"[0-9a-f]{64}", meta["source_policy_digest"]):
        sys.exit("ERROR: Manifest v2 source_policy_digest must be a 64-char lowercase hex SHA-256 digest")

    ar_id = meta["active_release_id"]
    ar_obj = meta["active_release"]
    if ar_id is None:
        if ar_obj is not None:
            sys.exit("ERROR: Manifest v2 active_release must be null when active_release_id is null")
    elif isinstance(ar_id, str) and ar_id != "":
        if not isinstance(ar_obj, dict):
            sys.exit("ERROR: Manifest v2 active_release must be an object when active_release_id is non-null")
        ar_str_keys = ("release_id", "status", "snapshot_hash", "manifest_hash")
        ar_int_keys = ("expected_restaurants", "expected_offers", "venue_count", "offer_count")
        for k in ar_str_keys:
            if k not in ar_obj or not isinstance(ar_obj[k], str):
                sys.exit(f"ERROR: Manifest v2 active_release.{k} missing or not a string")
        for k in ar_int_keys:
            if k not in ar_obj or not is_strict_int(ar_obj[k]):
                sys.exit(f"ERROR: Manifest v2 active_release.{k} missing or not an integer")
        if ar_obj["release_id"] != ar_id:
            sys.exit("ERROR: Manifest v2 active_release.release_id does not match active_release_id")
    else:
        sys.exit(f"ERROR: Manifest v2 active_release_id must be null or non-empty string (got {ar_id!r})")

    if not isinstance(meta["stable_counts"], dict):
        sys.exit("ERROR: Manifest v2 stable_counts must be an object")
    for k in ("catalog_venue", "catalog_offer", "source_policy"):
        if k not in meta["stable_counts"] or not is_strict_int(meta["stable_counts"][k]):
            sys.exit(f"ERROR: Manifest v2 stable_counts.{k} missing or not an integer")

    if not isinstance(meta["observed_counts"], dict):
        sys.exit("ERROR: Manifest v2 observed_counts must be an object")
    for k in ("users", "auth_session", "ai_request"):
        if k not in meta["observed_counts"] or not is_strict_int(meta["observed_counts"][k]):
            sys.exit(f"ERROR: Manifest v2 observed_counts.{k} missing or not an integer")

# Flyway version and table count are always protected by db-ops.lock against DDL.
if str(meta["flyway_version"]) != fw:
    sys.exit(f"ERROR: Flyway version mismatch (manifest={meta['flyway_version']}, restored={fw})")
if int(meta["tables"]) != int(tables):
    sys.exit(f"ERROR: Table count mismatch (manifest={meta['tables']}, restored={tables})")

if manifest_ver == 2:
    consistent = meta["catalog_snapshot_consistent"]
else:
    consistent = bool(meta.get("catalog_snapshot_consistent", True))

if not consistent:
    if req_consistent:
        sys.exit("ERROR: Manifest reports catalog_snapshot_consistent=false and --require-consistent-snapshot was set.")
    if direct_mode:
        level = "db_only_legacy_manifest" if manifest_ver == 1 else "db_only_inconsistent_snapshot"
    else:
        level = "degraded_legacy_manifest" if manifest_ver == 1 else "degraded_inconsistent_snapshot"
    print(f"false\t{manifest_ver}\t{level}")
    sys.exit(0)

stable = meta.get("stable_counts") or meta.get("counts") or {}
expected_active_rel = meta.get("active_release_id")
if manifest_ver == 1 and expected_active_rel == "NONE":
    expected_active_rel = None

expected = {
    "active_release_id": expected_active_rel,
    "catalog_revision": int(meta["catalog_revision"]),
    "catalog_venue": int(stable["catalog_venue"]),
    "catalog_offer": int(stable["catalog_offer"]),
    "source_policy": int(stable["source_policy"]),
}
actual = {
    "active_release_id": actual_active_rel,
    "catalog_revision": int(rev),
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
        rparts = os.environ.get("ACTIVE_REL_ROW", "").rstrip("\r\n").split("\t")
        if len(rparts) != 7:
            sys.exit("ERROR: Missing active_release details in restored DB")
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
    rparts = os.environ.get("ACTIVE_REL_ROW", "").rstrip("\r\n").split("\t")
    if len(rparts) != 7:
        sys.exit("ERROR: Missing active_release details in restored DB")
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
    print(f"ERROR: Restored DB state does not match backup manifest: {mismatches}", file=sys.stderr)
    sys.exit(1)

if direct_mode:
    level = "db_only" if manifest_ver == 2 else "db_only_legacy_manifest"
else:
    level = "full" if manifest_ver == 2 else "degraded_legacy_manifest"
print(f"true\t{manifest_ver}\t{level}")
INNER_PY
)"
  IFS=$'\t' read -r CATALOG_SNAPSHOT_CONSISTENT MANIFEST_VERSION_JSON VERIFICATION_LEVEL <<< "$verify_result"
  META_VERIFIED=true
fi

REPLAY_APPLIED=false
REPLAY_VERIFIED=false
if [[ -n "$REPLAY_SQL" ]]; then
  if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
    echo "ERROR: --replay-sql is forbidden in --verify-existing-db direct MySQL mode." >&2
    exit 2
  fi
  docker exec -i "$CONTAINER" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"' \
    < "$REPLAY_SQL"
  REPLAY_APPLIED=true
  verify_out="$(docker exec -i "$CONTAINER" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 -N -B "$MYSQL_DATABASE"' \
    < "$REPLAY_VERIFY_SQL")"
  if [[ "$verify_out" != "OK" && "$verify_out" != "1" ]]; then
    echo "ERROR: Post-replay verification assertion failed (got: '$verify_out')" >&2
    exit 1
  fi
  REPLAY_VERIFIED=true
fi

REVOKED_SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session WHERE revoked_at IS NOT NULL;")"
ACTIVE_SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session WHERE revoked_at IS NULL;")"

if [[ "$REQUIRE_CONSISTENT_SNAPSHOT" == "true" && "$CATALOG_SNAPSHOT_CONSISTENT" != "true" ]]; then
  echo "ERROR: --require-consistent-snapshot was set, but catalog_snapshot_consistent is '${CATALOG_SNAPSHOT_CONSISTENT}'." >&2
  exit 1
fi
if [[ "$DIRECT_MYSQL_MODE" == "true" && "$VERIFICATION_LEVEL" == "full" ]]; then
  echo "ERROR: Direct DB verification mode must never emit verification_level='full'." >&2
  exit 1
fi

END_TS="$(date +%s)"
RTO_SECONDS=$(( END_TS - START_TS ))

ACTIVE_REL_IS_NULL="$ACTIVE_REL_IS_NULL" ACTIVE_REL="$ACTIVE_REL" \
python3 - "$BACKUP_BASENAME" "$SHA_VERIFIED" "$META_VERIFIED" "$MANIFEST_VERSION_JSON" "$VERIFICATION_LEVEL" \
  "$CATALOG_SNAPSHOT_CONSISTENT" "$TMPFS_DATADIR" "$FLYWAY_VER" "$TABLE_COUNT" "$CATALOG_REV" \
  "$POLICY_DIGEST" "$VENUES" "$OFFERS" "$POLICIES" "$USERS" "$SESSIONS" "$REVOKED_SESSIONS" \
  "$ACTIVE_SESSIONS" "$AI_REQS" "$REPLAY_APPLIED" "$REPLAY_VERIFIED" "$RTO_SECONDS" <<'INNER_PY'
import json, os, sys
(
    backup_file, sha_v, meta_v, man_ver, ver_level, snap_cons, tmpfs_dd,
    fw_ver, tables, cat_rev, pol_dig, venues, offers, policies, users,
    sessions, rev_sess, act_sess, ai_reqs, rep_app, rep_ver, rto_s,
) = sys.argv[1:23]

active_rel = None if os.environ["ACTIVE_REL_IS_NULL"] == "1" else os.environ["ACTIVE_REL"]
report = {
    "status": "PASS",
    "backup_file": backup_file,
    "sha256_verified": sha_v == "true",
    "meta_verified": meta_v == "true",
    "manifest_version": None if man_ver == "null" else int(man_ver),
    "verification_level": ver_level,
    "catalog_snapshot_consistent": snap_cons == "true",
    "integrity_checks_passed": True,
    "tmpfs_datadir": tmpfs_dd == "true",
    "flyway_version": fw_ver,
    "tables": int(tables),
    "catalog_revision": int(cat_rev),
    "active_release_id": active_rel,
    "source_policy_digest": pol_dig,
    "counts": {
        "catalog_venue": int(venues),
        "catalog_offer": int(offers),
        "source_policy": int(policies),
        "users": int(users),
        "auth_session": int(sessions),
        "revoked_sessions": int(rev_sess),
        "active_sessions": int(act_sess),
        "ai_request": int(ai_reqs),
    },
    "replay_applied": rep_app == "true",
    "replay_verified": rep_ver == "true",
    "rto_seconds": int(rto_s),
}
print(json.dumps(report, indent=2))
INNER_PY

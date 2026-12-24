#!/usr/bin/env bash
# Isolated MySQL encrypted backup restore drill (spec docs/05-delivery/deployment-requirements.md §7.3 & §8).
# Decrypts and restores an encrypted backup into a completely isolated ephemeral MySQL container
# (zero host ports, --network none, tmpfs /var/lib/mysql, zero plaintext SQL on host disk),
# strictly binds target archive -> .sha256 -> .meta.json (hash + filename), requires .meta.json by default,
# checks Flyway V12, >= 53 tables, active release + source_policy + referential/auth/catalog/ledger integrity,
# requires paired --replay-verify-sql whenever --replay-sql is passed, and reports RTO.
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
ALLOW_LEGACY_NO_META=false
REQUIRE_CONSISTENT_SNAPSHOT=false
MYSQL_IMAGE="mysql:8.4.13@sha256:2eefa37102820b382a2655dd5f0d3c237dc9e7101881cf8606f0552b134676ac"

usage() {
  cat <<'EOF'
Usage: scripts/backup/restore-drill.sh --backup <file.sql.gz.cms|.age> --private-key <keyfile> [options]
  --backup <path>                   Encrypted backup file (.sql.gz.cms or .sql.gz.age); matching .sha256 and .meta.json are REQUIRED
  --private-key <path>              Private decryption key (OpenSSL PEM key or age identity file)
  --db-name <name>                  Target schema name inside isolated drill container (default: large_lunch_restore_drill)
  --replay-sql <path>               Optional SQL script replaying post-backup deletions/revocations (REQUIRES --replay-verify-sql)
  --replay-verify-sql <path>        SQL assertion returning 'OK' to verify post-replay state (paired with --replay-sql)
  --expected-flyway-version <ver>   Minimum expected Flyway version (default: 12)
  --min-tables <count>              Minimum expected base table count (default: 53 = 52 business + flyway_schema_history)
  --tmpfs-size <size>               Bounded in-memory tmpfs size for MySQL datadir (default: 512m)
  --require-consistent-snapshot     Fail if manifest reports catalog_snapshot_consistent=false
  --allow-legacy-no-meta            Allow restoring a legacy pre-manifest backup without .meta.json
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
    --require-consistent-snapshot) REQUIRE_CONSISTENT_SNAPSHOT=true; shift ;;
    --allow-legacy-no-meta) ALLOW_LEGACY_NO_META=true; shift ;;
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

# Checksum file is mandatory and MUST be strictly bound to the exact target archive filename and computed SHA-256.
[[ -r "${BACKUP_FILE}.sha256" ]] || {
  echo "ERROR: Missing required checksum file: ${BACKUP_FILE}.sha256" >&2
  exit 1
}

META_FILE="${BACKUP_FILE}.meta.json"
if [[ ! -r "$META_FILE" && "$ALLOW_LEGACY_NO_META" != "true" ]]; then
  echo "ERROR: Missing required backup manifest: ${META_FILE} (pass --allow-legacy-no-meta only for legacy archives)." >&2
  exit 1
fi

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
  (SELECT COUNT(*) FROM ai_reconciliation rec LEFT JOIN ai_request a ON a.request_id = rec.request_id WHERE a.request_id IS NULL),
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

ACTIVE_REL="$(mysql_q "SELECT COALESCE(active_release_id, 'NONE') FROM catalog_state WHERE state_id = 1;")"
CATALOG_REV="$(mysql_q "SELECT catalog_revision FROM catalog_state WHERE state_id = 1;")"
VENUES="$(mysql_q "SELECT COUNT(*) FROM catalog_venue;")"
OFFERS="$(mysql_q "SELECT COUNT(*) FROM catalog_offer;")"
POLICIES="$(mysql_q "SELECT COUNT(*) FROM source_policy;")"
USERS="$(mysql_q "SELECT COUNT(*) FROM users;")"
SESSIONS="$(mysql_q "SELECT COUNT(*) FROM auth_session;")"
AI_REQS="$(mysql_q "SELECT COUNT(*) FROM ai_request;")"

ACTIVE_REL_ROW=""
if [[ "$ACTIVE_REL" != "NONE" ]]; then
  ACTIVE_REL_ESC="$(printf '%s' "$ACTIVE_REL" | sed "s/'/''/g")"
  ACTIVE_REL_ROW="$(mysql_q "SELECT r.status, COALESCE(r.snapshot_hash,''), COALESCE(r.manifest_hash,''), r.expected_restaurants, r.expected_offers, (SELECT COUNT(*) FROM catalog_venue v WHERE v.release_id = r.release_id), (SELECT COUNT(*) FROM catalog_offer o WHERE o.release_id = r.release_id) FROM catalog_release r WHERE r.release_id = '${ACTIVE_REL_ESC}';")"
  [[ -n "$ACTIVE_REL_ROW" ]] || { echo "ERROR: Restored active_release_id '${ACTIVE_REL}' missing from catalog_release." >&2; exit 1; }
  IFS=$'\t' read -r ar_status ar_snap ar_man ar_exp_v ar_exp_o ar_act_v ar_act_o <<< "$ACTIVE_REL_ROW"
  [[ "$ar_status" == "PUBLISHED" ]] || { echo "ERROR: Restored active release '${ACTIVE_REL}' status is '${ar_status}' (expected PUBLISHED)." >&2; exit 1; }
  [[ "$ar_act_v" == "$ar_exp_v" && "$ar_act_o" == "$ar_exp_o" ]] || {
    echo "ERROR: Restored active release '${ACTIVE_REL}' count mismatch (venues ${ar_act_v}/${ar_exp_v}, offers ${ar_act_o}/${ar_exp_o})." >&2
    exit 1
  }
fi

POLICY_ROWS="$(mysql_q "SELECT channel, storage_allowed, display_allowed, llm_processing_allowed, COALESCE(DATE_FORMAT(expires_at, '%Y-%m-%dT%H:%i:%s.%f'), 'NULL'), COALESCE(evidence_ref, ''), revision FROM source_policy ORDER BY channel ASC;")"
POLICY_DIGEST="$(POLICY_ROWS="$POLICY_ROWS" python3 -c 'import hashlib, os; t = "\n".join(l.strip() for l in os.environ.get("POLICY_ROWS","").splitlines() if l.strip()); print(hashlib.sha256(t.encode("utf-8")).hexdigest())')"

# Compare pre-replay restored state against companion .meta.json manifest (mandatory by default).
META_VERIFIED=false
CATALOG_SNAPSHOT_CONSISTENT=false
if [[ -r "$META_FILE" ]]; then
  CATALOG_SNAPSHOT_CONSISTENT="$(ACTIVE_REL_ROW="$ACTIVE_REL_ROW" python3 - "$META_FILE" "$ACTUAL_SHA" "$(basename "$BACKUP_FILE")" "$FLYWAY_VER" "$TABLE_COUNT" "$ACTIVE_REL" "$CATALOG_REV" "$VENUES" "$OFFERS" "$POLICIES" "$POLICY_DIGEST" "$REQUIRE_CONSISTENT_SNAPSHOT" <<'INNER_PY'
import json, os, sys

(
    meta_path, actual_sha, base_name, fw, tables, rel, rev,
    venues, offers, policies, policy_digest, req_consistent_str,
) = sys.argv[1:13]
req_consistent = req_consistent_str == "true"

meta = json.loads(open(meta_path, encoding="utf-8").read())
if meta.get("archive") != base_name:
    sys.exit(f"ERROR: Manifest archive mismatch: {meta.get('archive')} != {base_name}")
if str(meta.get("sha256", "")).lower() != actual_sha.lower():
    sys.exit("ERROR: Manifest sha256 mismatch")

if meta.get("empty_db_mode") is True:
    sys.exit("ERROR: Backup manifest indicates empty_db_mode=true; cannot verify migrated database restore.")

# Flyway version and table count are always protected by db-ops.lock against DDL.
if str(meta["flyway_version"]) != fw:
    sys.exit(f"ERROR: Flyway version mismatch (manifest={meta['flyway_version']}, restored={fw})")
if int(meta["tables"]) != int(tables):
    sys.exit(f"ERROR: Table count mismatch (manifest={meta['tables']}, restored={tables})")

consistent = bool(meta.get("catalog_snapshot_consistent", True))
if not consistent:
    if req_consistent:
        sys.exit("ERROR: Manifest reports catalog_snapshot_consistent=false and --require-consistent-snapshot was set.")
    print("false")
    sys.exit(0)

stable = meta.get("stable_counts") or meta.get("counts") or {}
expected = {
    "active_release_id": str(meta["active_release_id"]),
    "catalog_revision": int(meta["catalog_revision"]),
    "catalog_venue": int(stable["catalog_venue"]),
    "catalog_offer": int(stable["catalog_offer"]),
    "source_policy": int(stable["source_policy"]),
}
actual = {
    "active_release_id": rel,
    "catalog_revision": int(rev),
    "catalog_venue": int(venues),
    "catalog_offer": int(offers),
    "source_policy": int(policies),
}
if "source_policy_digest" in meta:
    expected["source_policy_digest"] = str(meta["source_policy_digest"])
    actual["source_policy_digest"] = policy_digest

if meta.get("active_release") is not None:
    exp_ar = meta["active_release"]
    rparts = os.environ.get("ACTIVE_REL_ROW", "").strip().split("\t")
    if len(rparts) != 7:
        sys.exit("ERROR: Missing active_release details in restored DB")
    act_ar = {
        "release_id": rel,
        "status": rparts[0],
        "snapshot_hash": rparts[1],
        "manifest_hash": rparts[2],
        "expected_restaurants": int(rparts[3]),
        "expected_offers": int(rparts[4]),
        "venue_count": int(rparts[5]),
        "offer_count": int(rparts[6]),
    }
    expected["active_release"] = exp_ar
    actual["active_release"] = act_ar

mismatches = {k: (expected[k], actual[k]) for k in expected if expected[k] != actual[k]}
if mismatches:
    print(f"ERROR: Restored DB state does not match backup manifest: {mismatches}", file=sys.stderr)
    sys.exit(1)

print("true")
INNER_PY
)"
  META_VERIFIED=true
fi

REPLAY_APPLIED=false
REPLAY_VERIFIED=false
if [[ -n "$REPLAY_SQL" ]]; then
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

END_TS="$(date +%s)"
RTO_SECONDS=$(( END_TS - START_TS ))

cat <<EOF
{
  "status": "PASS",
  "backup_file": "$(basename "$BACKUP_FILE")",
  "sha256_verified": ${SHA_VERIFIED},
  "meta_verified": ${META_VERIFIED},
  "catalog_snapshot_consistent": ${CATALOG_SNAPSHOT_CONSISTENT},
  "integrity_checks_passed": true,
  "tmpfs_datadir": true,
  "flyway_version": "${FLYWAY_VER}",
  "tables": ${TABLE_COUNT},
  "catalog_revision": ${CATALOG_REV},
  "active_release_id": "${ACTIVE_REL}",
  "source_policy_digest": "${POLICY_DIGEST}",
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

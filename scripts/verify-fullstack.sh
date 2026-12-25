#!/usr/bin/env bash
# Full-stack local verification without Cloudflare:
#   1. Validates staging Compose, memory profiles, and Nginx parity via scripts/ops/check-staging-config.py
#   2. Boots real web(Nginx+SPA) + api(Java) + ai(FastAPI) + mysql(8.4.13) + redis(7.4.12+auth) + mailpit
#   3. Tests deploy/init-db-users.sh (pre-migrate -> Flyway V1-V12 -> post-migrate idempotent + negative checks)
#   4. Runs scripts/fullstack-e2e.py (SPA, CSP, 404s, ETag + caller X-Request-Id, Mailpit auth, Redis fallback, SSE, 413+CORS, log redaction)
#   5. Runs scripts/backup/backup-mysql.sh (dedicated llm_backup) + scripts/backup/restore-drill.sh (tmpfs, .meta.json, replay verify)
#   6. Runs scripts/ops/health-monitor.sh (dedicated llm_monitor; OK, disk ALERT, and backup-failure ALERT paths)
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

export LLM_FULLSTACK_PROJECT="llm-fs-$(python3 -c 'import secrets; print(secrets.token_hex(6))')"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/llm-fullstack.XXXXXXXX")"
stack=(docker compose -p "$LLM_FULLSTACK_PROJECT" -f compose.yaml -f compose.fullstack.local.yaml)

cleanup() {
  local status=$?
  if ((status)); then
    # Allowlist-only container status summary on failure (never dump raw api/ai/web logs which could re-leak secrets).
    echo "=== Full-stack verification failed (exit $status); allowlisted container status summary ===" >&2
    "${stack[@]}" ps -a --format 'table {{.Name}}	{{.Service}}	{{.State}}	{{.Status}}' || "${stack[@]}" ps -a || true
  fi
  "${stack[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "=== 1. Validate staging Compose, memory profiles & Nginx parity ==="
API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web \
  docker compose -f deploy/compose.staging.yaml --profile migration --profile tunnel config --no-env-resolution --quiet
python3 scripts/ops/check-staging-config.py
echo "OK: deploy/compose.staging.yaml and Nginx parity verified."

echo "=== 2. Build full-stack images (api, ai, web) ==="
"${stack[@]}" build api ai web

echo "=== 3. Validate standalone web image & staging/local Nginx configs via nginx -t ==="
WEB_IMAGE_ID="${LLM_FULLSTACK_PROJECT}-web:local"
docker run --rm --entrypoint nginx "$WEB_IMAGE_ID" -t
for conf in deploy/nginx.conf deploy/nginx.local.conf; do
  docker run --rm --add-host api:127.0.0.1 --entrypoint nginx \
    -v "$PWD/$conf:/etc/nginx/conf.d/default.conf:ro" \
    -v "$PWD/apps/web/deploy/security-headers.conf:/etc/nginx/snippets/llm-security-headers.conf:ro" \
    "$WEB_IMAGE_ID" -t
done
echo "OK: standalone web image and deploy/nginx*.conf passed nginx -t."

echo "=== 4. Start MySQL, Redis (with requirepass via config file), and Mailpit ==="
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis mailpit

echo "=== 5. Verify pre-migrate least-privilege DB accounts via deploy/init-db-users.sh ==="
mkdir -p "$TMP_DIR/env" "$TMP_DIR/keys" "$TMP_DIR/backups"
cat > "$TMP_DIR/env/mysql.env" <<'EOF'
MYSQL_DATABASE=large_lunch_local
MYSQL_ROOT_PASSWORD=local_root_only
EOF
cat > "$TMP_DIR/env/migration.env" <<'EOF'
DB_NAME=large_lunch_local
DB_MIGRATION_USER=llm_migrator
DB_MIGRATION_PASSWORD=local_migrator_only_pw
EOF
cat > "$TMP_DIR/env/api.env" <<'EOF'
DB_NAME=large_lunch_local
DB_APP_USER=llm_app
DB_APP_PASSWORD=local_app_only
EOF
cat > "$TMP_DIR/env/backup-db.env" <<'EOF'
DB_NAME=large_lunch_local
DB_BACKUP_USER=llm_backup
DB_BACKUP_PASSWORD=local_backup_only_pw
EOF
cat > "$TMP_DIR/env/monitor-db.env" <<'EOF'
DB_NAME=large_lunch_local
DB_MONITOR_USER=llm_monitor
DB_MONITOR_PASSWORD=local_monitor_only_pw
EOF
chmod 600 "$TMP_DIR/env/"*.env

# Regression test (astra-R2-P0-1): pre-create colliding DB 'largexlunch_local' (first '_' -> 'x') with sentinel data
# and prove deploy/init-db-users.sh skips it cleanly and NEVER drops a pre-existing database.
"${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -e "CREATE DATABASE largexlunch_local; CREATE TABLE largexlunch_local.sentinel_keep (id INT PRIMARY KEY); INSERT INTO largexlunch_local.sentinel_keep VALUES (42);"'

LUNCH_ENV_DIR="$TMP_DIR/env" \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
  bash deploy/init-db-users.sh --phase pre-migrate

sentinel_after_pre="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B -e "SELECT id FROM largexlunch_local.sentinel_keep;"')"
[[ "$sentinel_after_pre" == "42" ]] || { echo "ERROR: Pre-existing colliding DB largexlunch_local was modified or dropped during pre-migrate!" >&2; exit 1; }

echo "=== 6. Run one-shot Flyway migration as llm_migrator (TLS REQUIRED) & apply post-migrate grants ==="
"${stack[@]}" run --rm --no-deps \
  -e DB_HOST=mysql \
  -e DB_NAME=large_lunch_local \
  -e DB_MIGRATION_USER=llm_migrator \
  -e DB_MIGRATION_PASSWORD=local_migrator_only_pw \
  api migrate

# Run post-migrate twice to verify idempotency and all negative permission assertions.
for _ in 1 2; do
  LUNCH_ENV_DIR="$TMP_DIR/env" \
  LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
  LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
    bash deploy/init-db-users.sh --phase post-migrate
done

# Verify colliding DB 'largexlunch_local' survived post-migrate untouched, then clean it up.
sentinel_after_post="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B -e "SELECT id FROM largexlunch_local.sentinel_keep;"')"
[[ "$sentinel_after_post" == "42" ]] || { echo "ERROR: Pre-existing colliding DB largexlunch_local was modified or dropped during post-migrate!" >&2; exit 1; }
"${stack[@]}" exec -T mysql sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -e "DROP DATABASE largexlunch_local;"'

# Verify excess-grant revocation (additive-first reconcile removes manual excess SELECT on security_audit).
CHECK_SQL="GRANT SELECT ON large_lunch_local.security_audit TO 'llm_app'@'%';" \
  "${stack[@]}" exec -T -e CHECK_SQL mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -e "$CHECK_SQL"'
LUNCH_ENV_DIR="$TMP_DIR/env" \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
  bash deploy/init-db-users.sh --phase post-migrate

# Verify --phase pre-migrate refuses to run on an already-migrated DB with dedicated exit code 10,
# explicit refusal reason, and zero changes to llm_app SHOW GRANTS.
grants_before="$(CHECK_SQL="SHOW GRANTS FOR 'llm_app'@'%';" "${stack[@]}" exec -T -e CHECK_SQL mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B -r -e "$CHECK_SQL"' | sort)"
pre_rc=0
pre_out="$(LUNCH_ENV_DIR="$TMP_DIR/env" \
  LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
  LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
    bash deploy/init-db-users.sh --phase pre-migrate 2>&1)" || pre_rc=$?
if (( pre_rc != 10 )) || ! grep -q "REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED" <<< "$pre_out"; then
  echo "ERROR: Expected exit 10 + REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED from pre-migrate on migrated DB (got rc=$pre_rc)" >&2
  exit 1
fi
grants_after="$(CHECK_SQL="SHOW GRANTS FOR 'llm_app'@'%';" "${stack[@]}" exec -T -e CHECK_SQL mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B -r -e "$CHECK_SQL"' | sort)"
[[ "$grants_before" == "$grants_after" ]] || { echo "ERROR: Rejected pre-migrate unexpectedly altered llm_app grants!" >&2; exit 1; }

echo "=== 7. Start ai, api, web (read-only rootfs, cap_drop ALL) and load synthetic demo.sql ==="
"${stack[@]}" up -d --wait --wait-timeout 180 ai api web
"${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"' \
  < services/business-api/llm-bootstrap/src/test/resources/catalog/demo.sql

echo "=== 8. Run full-stack integration E2E ==="
python3 scripts/fullstack-e2e.py

echo "=== 9. Verify off-host keypair, encrypted MySQL backup (llm_backup) + isolated tmpfs restore drill ==="
bash scripts/backup/generate-backup-keypair.sh --out-dir "$TMP_DIR/keys" --mode openssl-cms

BACKUP_SKIP_ENV_FILE=1 \
LUNCH_ROOT="$TMP_DIR" \
LUNCH_ENV_DIR="$TMP_DIR/env" \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
BACKUP_DIR="$TMP_DIR/backups" \
BACKUP_CRYPTO=openssl-cms \
BACKUP_PUBLIC_KEY="$TMP_DIR/keys/backup-public.crt" \
  bash scripts/backup/backup-mysql.sh

LATEST_BACKUP="$(find "$TMP_DIR/backups" -maxdepth 1 -name 'mysql-*.sql.gz.cms' | sort | tail -n 1)"
test -s "$LATEST_BACKUP"
test -s "${LATEST_BACKUP}.sha256"
test -s "${LATEST_BACKUP}.meta.json"

# Pick one active session to revoke and one active session to preserve during replay verification.
ACTIVE_IDS="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot -N -B "$MYSQL_DATABASE" -e "SELECT session_id FROM auth_session WHERE revoked_at IS NULL ORDER BY created_at ASC LIMIT 2;"')"
REVOKE_SID="$(printf '%s\n' "$ACTIVE_IDS" | sed -n '1p')"
KEEP_SID="$(printf '%s\n' "$ACTIVE_IDS" | sed -n '2p')"
test -n "$REVOKE_SID"
test -n "$KEEP_SID"

cat > "$TMP_DIR/replay.sql" <<SQL
UPDATE auth_session SET revoked_at = UTC_TIMESTAMP(6) WHERE session_id = '${REVOKE_SID}' AND revoked_at IS NULL;
UPDATE source_policy SET display_allowed = 'DENIED' WHERE channel = 'UBER_EATS';
SQL
cat > "$TMP_DIR/replay-verify.sql" <<SQL
SELECT CASE
  WHEN (SELECT COUNT(*) FROM auth_session WHERE session_id = '${REVOKE_SID}' AND revoked_at IS NOT NULL) = 1
   AND (SELECT COUNT(*) FROM auth_session WHERE session_id = '${KEEP_SID}' AND revoked_at IS NULL) = 1
   AND (SELECT display_allowed FROM source_policy WHERE channel = 'UBER_EATS') = 'DENIED'
  THEN 'OK'
  ELSE 'FAIL'
END;
SQL

bash scripts/backup/restore-drill.sh \
  --backup "$LATEST_BACKUP" \
  --private-key "$TMP_DIR/keys/backup-private.key" \
  --expected-source-db large_lunch_local \
  --replay-sql "$TMP_DIR/replay.sql" \
  --replay-verify-sql "$TMP_DIR/replay-verify.sql" | tee "$TMP_DIR/restore-report.json"
grep -q '"meta_verified": true' "$TMP_DIR/restore-report.json"
grep -q '"replay_verified": true' "$TMP_DIR/restore-report.json"

echo "=== 10. Verify ops health monitor (llm_monitor; OK, disk ALERT, backup-failure ALERT) ==="
LUNCH_ROOT="$TMP_DIR" \
LUNCH_ENV_DIR="$TMP_DIR/env" \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
LUNCH_COMPOSE_EXTRA_FILE="$PWD/compose.fullstack.local.yaml" \
BACKUP_DIR="$TMP_DIR/backups" \
MAX_DISK_USED_PCT=99 \
  bash scripts/ops/health-monitor.sh | tee "$TMP_DIR/monitor-ok.json"
grep -q '"status":"OK"' "$TMP_DIR/monitor-ok.json"

if LUNCH_ROOT="$TMP_DIR" \
   LUNCH_ENV_DIR="$TMP_DIR/env" \
   LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
   LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
   LUNCH_COMPOSE_EXTRA_FILE="$PWD/compose.fullstack.local.yaml" \
   BACKUP_DIR="$TMP_DIR/backups" \
   MAX_DISK_USED_PCT=1 \
     bash scripts/ops/health-monitor.sh > "$TMP_DIR/monitor-alert.json"; then
  echo "ERROR: health-monitor.sh expected ALERT exit code when MAX_DISK_USED_PCT=1" >&2
  exit 1
fi
grep -q '"disk_usage_high:' "$TMP_DIR/monitor-alert.json"

# Simulate failed latest scheduled backup run and confirm monitor alerts even when older success exists.
printf '{"status":"failed","ts":"2026-12-25T00:00:00Z","epoch":1798156800,"prefix":"mysql","archive":"failed","r2_uploaded":false}\n' > "$TMP_DIR/backups/latest-scheduled-status.json"
cp "$TMP_DIR/backups/latest-scheduled-status.json" "$TMP_DIR/backups/latest-status.json"
if LUNCH_ROOT="$TMP_DIR" \
   LUNCH_ENV_DIR="$TMP_DIR/env" \
   LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
   LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
   LUNCH_COMPOSE_EXTRA_FILE="$PWD/compose.fullstack.local.yaml" \
   BACKUP_DIR="$TMP_DIR/backups" \
   MAX_DISK_USED_PCT=99 \
     bash scripts/ops/health-monitor.sh > "$TMP_DIR/monitor-bk-alert.json"; then
  echo "ERROR: health-monitor.sh expected ALERT exit code on failed latest-status.json" >&2
  exit 1
fi
grep -q '"backup_last_run_failed:failed"' "$TMP_DIR/monitor-bk-alert.json"
echo "OK: health-monitor.sh verified OK, disk ALERT, and backup-failure ALERT paths."

echo "=== ALL FULL-STACK PHASE 1 VERIFICATIONS PASSED ==="

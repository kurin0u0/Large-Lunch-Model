#!/usr/bin/env bash
# Full-stack local verification without Cloudflare:
#   1. Boots real web(Nginx+SPA) + api(Java) + ai(FastAPI) + mysql(8.4.13) + redis(7.4.12+auth) + mailpit
#   2. Tests deploy/init-db-users.sh (least-privilege llm_migrator DDL vs llm_app DML + TLS required)
#   3. Runs one-shot Flyway V1-V12 migration as llm_migrator and loads demo.sql
#   4. Runs scripts/fullstack-e2e.py (SPA, CSP, 404 blocks, ETag 304, real Mailpit auth, Redis fallback, SSE, log redaction)
#   5. Runs scripts/backup/backup-mysql.sh (public-key encrypted) + scripts/backup/restore-drill.sh (isolated RTO drill)
#   6. Runs scripts/ops/health-monitor.sh against the live stack
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

export LLM_FULLSTACK_PROJECT="llm-fs-$(python3 -c 'import secrets; print(secrets.token_hex(6))')"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/llm-fullstack.XXXXXXXX")"
stack=(docker compose -p "$LLM_FULLSTACK_PROJECT" -f compose.yaml -f compose.fullstack.local.yaml)

cleanup() {
  local status=$?
  if ((status)); then
    echo "=== Full-stack verification failed (exit $status); dumping container state ===" >&2
    "${stack[@]}" ps -a || true
    "${stack[@]}" logs --tail 50 api ai web || true
  fi
  "${stack[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "=== 1. Validate staging Compose & Nginx templates ==="
API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web \
  docker compose -f deploy/compose.staging.yaml --profile migration --profile tunnel config --no-env-resolution --quiet
echo "OK: deploy/compose.staging.yaml schema valid."

echo "=== 2. Build full-stack images (api, ai, web) ==="
"${stack[@]}" build api ai web

echo "=== 3. Validate staging & local Nginx configs via nginx -t ==="
WEB_IMAGE_ID="${LLM_FULLSTACK_PROJECT}-web:local"
for conf in deploy/nginx.conf deploy/nginx.local.conf; do
  docker run --rm --add-host api:127.0.0.1 --entrypoint nginx \
    -v "$PWD/$conf:/etc/nginx/conf.d/default.conf:ro" \
    -v "$PWD/apps/web/deploy/security-headers.conf:/etc/nginx/snippets/llm-security-headers.conf:ro" \
    "$WEB_IMAGE_ID" -t
done
echo "OK: deploy/nginx.conf and deploy/nginx.local.conf passed nginx -t."

echo "=== 4. Start MySQL, Redis (with requirepass), and Mailpit ==="
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis mailpit

echo "=== 5. Verify least-privilege DB accounts via deploy/init-db-users.sh ==="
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
chmod 600 "$TMP_DIR/env/"*.env

LUNCH_ENV_DIR="$TMP_DIR/env" \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
  bash deploy/init-db-users.sh

echo "=== 6. Run one-shot Flyway migration as llm_migrator (TLS REQUIRED) ==="
"${stack[@]}" run --rm --no-deps \
  -e DB_HOST=mysql \
  -e DB_NAME=large_lunch_local \
  -e DB_MIGRATION_USER=llm_migrator \
  -e DB_MIGRATION_PASSWORD=local_migrator_only_pw \
  api migrate

echo "=== 7. Start ai, api, web (read-only rootfs, cap_drop ALL) and load synthetic demo.sql ==="
"${stack[@]}" up -d --wait --wait-timeout 180 ai api web
"${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --default-character-set=utf8mb4 "$MYSQL_DATABASE"' \
  < services/business-api/llm-bootstrap/src/test/resources/catalog/demo.sql

echo "=== 8. Run full-stack integration E2E (SPA, CSP, 404, ETag, Mailpit auth, Redis fallback, SSE) ==="
python3 scripts/fullstack-e2e.py

echo "=== 9. Verify encrypted MySQL backup + isolated restore drill ==="
openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
  -subj "/CN=large-lunch-local-drill" \
  -keyout "$TMP_DIR/keys/backup-private.key" \
  -out "$TMP_DIR/keys/backup-public.crt" >/dev/null 2>&1
chmod 600 "$TMP_DIR/keys/backup-private.key"

BACKUP_SKIP_ENV_FILE=1 \
LUNCH_COMPOSE_PROJECT="$LLM_FULLSTACK_PROJECT" \
LUNCH_COMPOSE_FILE="$PWD/compose.yaml" \
BACKUP_DIR="$TMP_DIR/backups" \
BACKUP_CRYPTO=openssl-cms \
BACKUP_PUBLIC_KEY="$TMP_DIR/keys/backup-public.crt" \
  bash scripts/backup/backup-mysql.sh

LATEST_BACKUP="$(find "$TMP_DIR/backups" -maxdepth 1 -name 'mysql-*.sql.gz.cms' | sort | tail -n 1)"
test -s "$LATEST_BACKUP"
cat > "$TMP_DIR/replay.sql" <<'SQL'
UPDATE auth_session SET revoked_at = COALESCE(revoked_at, UTC_TIMESTAMP(6));
SQL
bash scripts/backup/restore-drill.sh \
  --backup "$LATEST_BACKUP" \
  --private-key "$TMP_DIR/keys/backup-private.key" \
  --replay-sql "$TMP_DIR/replay.sql"

echo "=== 10. Verify ops health monitor (OK path + alert trigger path) ==="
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
echo "OK: health-monitor.sh verified both OK and ALERT paths."

echo "=== ALL FULL-STACK PHASE 1 VERIFICATIONS PASSED ==="

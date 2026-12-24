#!/usr/bin/env bash
# Executed on the protected staging host. Never consume the job's workspace as durable storage.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$SCRIPT_DIR"

validate_image_refs() {
  : "${API_IMAGE:?}" "${AI_IMAGE:?}" "${WEB_IMAGE:?}"
  local ref
  for ref in "$API_IMAGE" "$AI_IMAGE" "$WEB_IMAGE"; do
    [[ "$ref" =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]] || {
      echo "Refusing non-digest or untrusted image reference: $ref" >&2
      exit 2
    }
  done
}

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

parse_mem_mib() {
  local raw; raw="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  if [[ "$raw" =~ ^([0-9]+)(mb|m)$ ]]; then
    echo "${BASH_REMATCH[1]}"
  elif [[ "$raw" =~ ^([0-9]+)(gb|g)$ ]]; then
    echo $(( BASH_REMATCH[1] * 1024 ))
  else
    echo "Unsupported memory unit: $1" >&2
    return 1
  fi
}

# Safe allowlist parser for host.env (never executes arbitrary shell code, cannot overwrite image digests).
load_host_env() {
  local file="$1"
  check_env_perms "$file"
  local line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^([A-Z0-9_]+)=(.*)$ ]] || {
      echo "Refusing malformed line in $file" >&2
      exit 3
    }
    key="${BASH_REMATCH[1]}"
    val="${BASH_REMATCH[2]}"
    case "$key" in
      MYSQL_MEM_LIMIT|MYSQL_INNODB_BUFFER_POOL_SIZE|MYSQL_MAX_CONNECTIONS|\
      REDIS_MEM_LIMIT|REDIS_MAXMEMORY|API_MEM_LIMIT|AI_MEM_LIMIT|\
      WEB_MEM_LIMIT|CLOUDFLARED_MEM_LIMIT|LUNCH_EDGE_NETWORK|LUNCH_ENV_NAME)
        [[ "$val" =~ ^[A-Za-z0-9._-]+$ ]] || {
          echo "Refusing unsafe value for $key in $file" >&2
          exit 3
        }
        export "${key}=${val}"
        ;;
      *)
        echo "Refusing non-whitelisted key '$key' in $file" >&2
        exit 3
        ;;
    esac
  done < "$file"
}

validate_image_refs

root="${LUNCH_ROOT:-/opt/large-lunch}"
export LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$root/env}"
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"

mkdir -p "$root/backups" "$root/staging"

# Host-side mutual exclusion lock preventing overlapping deploys (new/old workflows or manual runs).
LOCK_FILE="$root/staging/deploy.lock"
if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK_FILE"
  flock -n 9 || { echo "ERROR: Another deployment is already running ($LOCK_FILE)." >&2; exit 4; }
fi

if [[ -e "$LUNCH_ENV_DIR/host.env" ]]; then
  load_host_env "$LUNCH_ENV_DIR/host.env"
fi

# Re-verify image digests after host.env load (defense in depth).
validate_image_refs

# Verify strict 600/400 permissions on all required and optional env files.
for file in mysql redis migration api ai; do
  env_path="$LUNCH_ENV_DIR/$file.env"
  test -s "$env_path" || { echo "Missing or empty env file: $env_path" >&2; exit 3; }
  check_env_perms "$env_path"
done
for opt in backup backup-db monitor-db tunnel; do
  opt_path="$LUNCH_ENV_DIR/$opt.env"
  if [[ -e "$opt_path" ]]; then
    check_env_perms "$opt_path"
  fi
done

# Validate REDIS_MAXMEMORY stays strictly below REDIS_MEM_LIMIT (leaves >= 32 MiB headroom for AOF/allocator).
redis_lim_mib="$(parse_mem_mib "${REDIS_MEM_LIMIT:-256m}")"
redis_max_mib="$(parse_mem_mib "${REDIS_MAXMEMORY:-192mb}")"
if (( redis_max_mib + 32 > redis_lim_mib )); then
  echo "ERROR: REDIS_MAXMEMORY (${REDIS_MAXMEMORY:-192mb}) must be at least 32 MiB below REDIS_MEM_LIMIT (${REDIS_MEM_LIMIT:-256m}) so noeviction triggers before OOM killer." >&2
  exit 3
fi

# Cross-file credential consistency checks.
mysql_db="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_DATABASE)"
mig_db="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_NAME)"
api_db="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_NAME)"
[[ "$mysql_db" == "$mig_db" && "$mysql_db" == "$api_db" ]] || {
  echo "ERROR: DB_NAME mismatch across mysql.env, migration.env, and api.env." >&2; exit 3
}
redis_pw="$(read_env_val "$LUNCH_ENV_DIR/redis.env" REDIS_PASSWORD)"
api_redis_pw="$(read_env_val "$LUNCH_ENV_DIR/api.env" REDIS_PASSWORD 2>/dev/null || true)"
[[ -n "$redis_pw" && "$redis_pw" == "$api_redis_pw" ]] || {
  echo "ERROR: REDIS_PASSWORD missing or mismatched between redis.env and api.env." >&2; exit 3
}
api_j2a="$(read_env_val "$LUNCH_ENV_DIR/api.env" JAVA_TO_AI_TOKEN)"
ai_j2a="$(read_env_val "$LUNCH_ENV_DIR/ai.env" JAVA_TO_AI_TOKEN)"
api_a2j="$(read_env_val "$LUNCH_ENV_DIR/api.env" AI_TO_JAVA_TOKEN)"
ai_a2j="$(read_env_val "$LUNCH_ENV_DIR/ai.env" AI_TO_JAVA_TOKEN)"
[[ -n "$api_j2a" && "$api_j2a" == "$ai_j2a" && -n "$api_a2j" && "$api_a2j" == "$ai_a2j" ]] || {
  echo "ERROR: Internal service token mismatch between api.env and ai.env." >&2; exit 3
}
api_provider="$(read_env_val "$LUNCH_ENV_DIR/api.env" AI_PROVIDER 2>/dev/null || echo mock)"
ai_provider="$(read_env_val "$LUNCH_ENV_DIR/ai.env" AI_PROVIDER 2>/dev/null || echo mock)"
[[ "$api_provider" == "$ai_provider" ]] || {
  echo "ERROR: AI_PROVIDER mismatch between api.env ($api_provider) and ai.env ($ai_provider)." >&2; exit 3
}

# Fail-closed Phase 2 placeholder & empty-value check on api.env (prevents rolling out broken auth/mail/Turnstile).
check_phase2_api_env() {
  local api_env="$LUNCH_ENV_DIR/api.env"
  local origins hosts ts_secret mail_from smtp_host smtp_pass
  origins="$(read_env_val "$api_env" AUTH_ALLOWED_ORIGINS 2>/dev/null || true)"
  hosts="$(read_env_val "$api_env" TURNSTILE_ALLOWED_HOSTNAMES 2>/dev/null || true)"
  ts_secret="$(read_env_val "$api_env" TURNSTILE_SECRET_KEY 2>/dev/null || true)"
  mail_from="$(read_env_val "$api_env" MAIL_FROM_ADDRESS 2>/dev/null || true)"
  smtp_host="$(read_env_val "$api_env" SMTP_HOST 2>/dev/null || true)"
  smtp_pass="$(read_env_val "$api_env" SMTP_PASSWORD 2>/dev/null || true)"

  if [[ -z "$origins" ]] || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME|example\.com|example\.test|localhost|127\.0\.0\.1)' <<< "$origins"; then
    echo "ERROR: AUTH_ALLOWED_ORIGINS in api.env is empty or still contains a placeholder/local value." >&2
    exit 3
  fi
  if [[ -z "$hosts" ]] || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME|example\.com|example\.test|localhost|127\.0\.0\.1)' <<< "$hosts"; then
    echo "ERROR: TURNSTILE_ALLOWED_HOSTNAMES in api.env is empty or still contains a placeholder/local value." >&2
    exit 3
  fi
  if [[ -z "$ts_secret" ]] || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME)' <<< "$ts_secret" || [[ "$ts_secret" =~ ^[123]x0+[A-F]{2}$ ]]; then
    echo "ERROR: TURNSTILE_SECRET_KEY in api.env is empty, placeholder, or a Cloudflare test key." >&2
    exit 3
  fi
  if [[ -z "$mail_from" ]] || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME|example\.com|\.test$)' <<< "$mail_from"; then
    echo "ERROR: MAIL_FROM_ADDRESS in api.env is empty or still contains a placeholder/test domain." >&2
    exit 3
  fi
  if [[ -z "$smtp_host" ]] || grep -Eqi '^(localhost|mailpit|127\.0\.0\.1)$' <<< "$smtp_host" || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME)' <<< "$smtp_host"; then
    echo "ERROR: SMTP_HOST in api.env is empty or points to a local/placeholder server." >&2
    exit 3
  fi
  if [[ -z "$smtp_pass" ]] || grep -Eqi '(PHASE2_REPLACE|CHANGE_ME)' <<< "$smtp_pass"; then
    echo "ERROR: SMTP_PASSWORD in api.env is empty or still contains a placeholder value." >&2
    exit 3
  fi
}
check_phase2_api_env

# Legacy upgrade safety guards (see docs/staging-deployment/lld-neon.md upgrade runbook).
target_mysql_vol="${LUNCH_ENV_NAME:-llm-staging}-mysql-data"
legacy_mysql_vol="${COMPOSE_PROJECT}_mysql-data"
if ! docker volume inspect "$target_mysql_vol" >/dev/null 2>&1 && docker volume inspect "$legacy_mysql_vol" >/dev/null 2>&1; then
  echo "ERROR: Legacy volume '$legacy_mysql_vol' detected while target volume '$target_mysql_vol' does not exist." >&2
  echo "       Aborting to avoid booting an empty database. Follow the volume migration runbook in docs/staging-deployment/lld-neon.md." >&2
  exit 5
fi
if docker ps -a --filter "label=com.docker.compose.project=${COMPOSE_PROJECT}" --filter "label=com.docker.compose.service=nginx" --format '{{.ID}}' | grep -q .; then
  echo "ERROR: Legacy 'nginx' container detected in project '${COMPOSE_PROJECT}' (conflicts with fixed proxy IP 172.30.83.2)." >&2
  echo "       Follow the one-time legacy proxy upgrade runbook in docs/staging-deployment/lld-neon.md before deploying." >&2
  exit 5
fi
if [[ -s "$root/staging/last-good" ]] && [[ "$(wc -l < "$root/staging/last-good")" -lt 3 ]]; then
  echo "ERROR: Legacy 2-line $root/staging/last-good detected. Migrate release record per docs/staging-deployment/lld-neon.md before deploying." >&2
  exit 5
fi

# Generate Nginx CORS allowlist snippet from AUTH_ALLOWED_ORIGINS so edge 413 responses honor allowed CORS origins.
generate_cors_snippet() {
  local out="$1"
  local origins_csv origin tmp
  origins_csv="$(read_env_val "$LUNCH_ENV_DIR/api.env" AUTH_ALLOWED_ORIGINS)"
  tmp="$(mktemp "$root/staging/cors-origins.XXXXXXXX")"
  {
    echo "# Generated by deploy/staging.sh from AUTH_ALLOWED_ORIGINS for edge 413 CORS alignment."
    echo 'map $http_origin $lunch_cors_origin {'
    echo '    default "";'
    IFS=',' read -ra origin_arr <<< "$origins_csv"
    for origin in "${origin_arr[@]}"; do
      origin="$(printf '%s' "$origin" | xargs)"
      [[ -z "$origin" ]] && continue
      [[ "$origin" =~ ^https://[A-Za-z0-9.:-]+$ ]] || {
        echo "ERROR: Unsafe origin in AUTH_ALLOWED_ORIGINS: $origin" >&2
        rm -f "$tmp"
        exit 3
      }
      printf '    "%s" "%s";\n' "$origin" "$origin"
    done
    echo '}'
  } > "$tmp"
  chmod 644 "$tmp"
  mv "$tmp" "$out"
}

stack=(docker compose -p "$COMPOSE_PROJECT" -f "$root/staging/compose.staging.yaml")

# Stage candidate configs before installing to active staging directory.
CANDIDATE_DIR="$(mktemp -d "$root/staging/candidate.XXXXXXXX")"
trap 'rm -rf "$CANDIDATE_DIR"' EXIT
install -m 600 compose.staging.yaml "$CANDIDATE_DIR/compose.staging.yaml"
install -m 644 nginx.conf "$CANDIDATE_DIR/nginx.conf"
install -m 644 ../apps/web/deploy/security-headers.conf "$CANDIDATE_DIR/security-headers.conf"
generate_cors_snippet "$CANDIDATE_DIR/cors-origins.conf"

install_configs_from() {
  local src="$1"
  install -m 600 "$src/compose.staging.yaml" "$root/staging/compose.staging.yaml"
  install -m 644 "$src/nginx.conf" "$root/staging/nginx.conf"
  install -m 644 "$src/security-headers.conf" "$root/staging/security-headers.conf"
  install -m 644 "$src/cors-origins.conf" "$root/staging/cors-origins.conf"
}

install_configs_from "$CANDIDATE_DIR"

"${stack[@]}" config --quiet
"${stack[@]}" pull api ai web
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis

# Record pre-migration Flyway version (non-fatal on fresh empty DB).
pre_flyway="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "SELECT COALESCE(MAX(version), \"NONE\") FROM flyway_schema_history WHERE success = 1;"' 2>/dev/null || echo "NONE")"
echo "Pre-migration Flyway version: ${pre_flyway}"

# Encrypted, checksum-verified pre-deploy backup (zero plaintext on disk; unified retention with scheduled backups).
LUNCH_ROOT="$root" \
LUNCH_ENV_DIR="$LUNCH_ENV_DIR" \
LUNCH_COMPOSE_PROJECT="$COMPOSE_PROJECT" \
LUNCH_COMPOSE_FILE="$root/staging/compose.staging.yaml" \
BACKUP_PREFIX="pre" \
BACKUP_SKIP_R2="${PRE_DEPLOY_SKIP_R2:-true}" \
  bash "$REPO_ROOT/scripts/backup/backup-mysql.sh"

# Run one-shot Flyway migration under shared DB ops lock so scheduled backups cannot collide with DDL.
run_migration() {
  "${stack[@]}" run --rm --no-deps migration
}
if command -v flock >/dev/null 2>&1; then
  (
    exec 8>"$root/backups/db-ops.lock"
    flock -w 300 8 || { echo "ERROR: Timed out waiting for DB ops lock before migration." >&2; exit 4; }
    run_migration
  )
else
  run_migration
fi

failed_mig="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;"')"
if [[ "$failed_mig" != "0" ]]; then
  echo "ERROR: Flyway reports $failed_mig failed migration(s). Freeze writes and follow partial-migration runbook in docs/staging-deployment/hld-neon.md." >&2
  exit 1
fi
post_flyway="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "SELECT COALESCE(MAX(version), \"NONE\") FROM flyway_schema_history WHERE success = 1;"')"
echo "Post-migration Flyway version: ${post_flyway} (was: ${pre_flyway})"

verify_tunnel_ready() {
  local cid status restarts_before restarts_after
  "${stack[@]}" --profile tunnel up -d --no-deps cloudflared
  cid="$("${stack[@]}" --profile tunnel ps -q cloudflared | head -n 1)"
  [[ -n "$cid" ]] || { echo "ERROR: cloudflared container missing after startup." >&2; return 1; }
  status="$(docker inspect --format '{{.State.Status}}' "$cid" 2>/dev/null || echo unknown)"
  restarts_before="$(docker inspect --format '{{.RestartCount}}' "$cid" 2>/dev/null || echo -1)"
  [[ "$status" == "running" ]] || { echo "ERROR: cloudflared status is '$status'." >&2; return 1; }
  sleep 5
  status="$(docker inspect --format '{{.State.Status}}' "$cid" 2>/dev/null || echo unknown)"
  restarts_after="$(docker inspect --format '{{.RestartCount}}' "$cid" 2>/dev/null || echo -1)"
  if [[ "$status" != "running" || "$restarts_after" != "$restarts_before" ]]; then
    echo "ERROR: cloudflared unstable (status=$status, restarts $restarts_before -> $restarts_after)." >&2
    return 1
  fi
  if [[ -n "${STAGING_PUBLIC_HEALTH_URL:-}" ]]; then
    local ok=false i
    for i in $(seq 1 6); do
      if curl -fsS -m 5 "$STAGING_PUBLIC_HEALTH_URL" | grep -q '^ok$'; then
        ok=true
        break
      fi
      sleep 5
    done
    [[ "$ok" == "true" ]] || { echo "ERROR: External HTTPS health check failed: $STAGING_PUBLIC_HEALTH_URL" >&2; return 1; }
  fi
}

rollout() {
  "${stack[@]}" up -d --wait --wait-timeout 180 --no-deps ai api &&
  "${stack[@]}" up -d --wait --wait-timeout 90 --force-recreate --no-deps web &&
  "${stack[@]}" exec -T web sh -ec '
    wget -qO- http://127.0.0.1:8080/healthz | grep -q "^ok$"
    html=$(wget -S -O - http://127.0.0.1:8080/ 2>&1)
    printf "%s" "$html" | grep -q "<div id=\"root\">"
    printf "%s" "$html" | grep -qi "Content-Security-Policy:"
    printf "%s" "$html" | grep -qi "X-Content-Type-Options: nosniff"
    printf "%s" "$html" | grep -qi "X-Frame-Options: DENY"
    printf "%s" "$html" | grep -qi "Referrer-Policy: strict-origin-when-cross-origin"
    wget -qO- http://127.0.0.1:8080/theme-init.js | grep -q "llm-theme"
    wget -qO- http://127.0.0.1:8080/api/v1/restaurants | grep -q "\"code\":\"OK\""
    wget -qO- http://127.0.0.1:8080/api/v1/agents | grep -q "\"code\":\"OK\""
    for path in internal/v1/agents INTERNAL/v1/agents actuator/health swagger-ui/index.html swagger-ui.html Swagger-UI.html v3/api-docs v3/api-docs.yaml V3/API-DOCS.YAML doc.html mockServiceWorker.js; do
      wget -S -O /dev/null "http://127.0.0.1:8080/$path" 2>&1 | grep -q "404 Not Found"
    done' &&
  if [[ -s "$LUNCH_ENV_DIR/tunnel.env" ]]; then
    verify_tunnel_ready
  fi
}

if ! rollout; then
  if [[ -s "$root/staging/last-good" ]] && [[ "$(wc -l < "$root/staging/last-good")" -ge 3 ]]; then
    echo 'Rollout failed; rolling application images AND paired configs back to the last verified release.' >&2
    if [[ -d "$root/staging/last-good-config" ]]; then
      install_configs_from "$root/staging/last-good-config"
    else
      echo 'WARNING: last-good-config directory missing; rolling back image digests only.' >&2
    fi
    { read -r API_IMAGE; read -r AI_IMAGE; read -r WEB_IMAGE; } < "$root/staging/last-good"
    export API_IMAGE AI_IMAGE WEB_IMAGE
    validate_image_refs
    rollout
  fi
  exit 1
fi

# Atomically save verified configs and image digests ONLY after rollout + smoke + tunnel readiness succeed.
LAST_GOOD_CFG_TMP="$(mktemp -d "$root/staging/last-good-config.XXXXXXXX")"
install -m 600 "$CANDIDATE_DIR/compose.staging.yaml" "$LAST_GOOD_CFG_TMP/compose.staging.yaml"
install -m 644 "$CANDIDATE_DIR/nginx.conf" "$LAST_GOOD_CFG_TMP/nginx.conf"
install -m 644 "$CANDIDATE_DIR/security-headers.conf" "$LAST_GOOD_CFG_TMP/security-headers.conf"
install -m 644 "$CANDIDATE_DIR/cors-origins.conf" "$LAST_GOOD_CFG_TMP/cors-origins.conf"
rm -rf "$root/staging/last-good-config.prev"
if [[ -d "$root/staging/last-good-config" ]]; then
  mv "$root/staging/last-good-config" "$root/staging/last-good-config.prev"
fi
mv "$LAST_GOOD_CFG_TMP" "$root/staging/last-good-config"
rm -rf "$root/staging/last-good-config.prev"

LAST_GOOD_TMP="$(mktemp "$root/staging/last-good.XXXXXXXX")"
printf '%s\n%s\n%s\n' "$API_IMAGE" "$AI_IMAGE" "$WEB_IMAGE" > "$LAST_GOOD_TMP"
mv "$LAST_GOOD_TMP" "$root/staging/last-good"

#!/usr/bin/env bash
# Executed on the protected staging host. Never consume the job's workspace as durable storage.
# Release model:
#   - Before staging or modifying anything, deploy/release_manager.py validates `current` and `previous`
#     (each must either not exist or be a symlink to a valid normal `rel-*` dir without `.failed-release`).
#   - Every candidate release is staged in its own immutable directory under $LUNCH_ROOT/staging/releases/rel-...
#     containing ALL 4 config files (compose.staging.yaml, nginx.conf, security-headers.conf, cors-origins.conf)
#     AND the 3 pinned image digests (images.env).
#   - All managed env files pass strict KEY=VALUE syntax validation (no quotes, '$' expansion, 'export', or duplicate keys)
#     before being read or passed to Compose.
#   - All pre-rollout steps (config check, pull, mysql/redis startup, pre-deploy backup, Flyway migration with
#     SELECT DATABASE() verification, and shared exact llm_app grant/column/role verification via deploy/verify_db_grants.py)
#     execute against the candidate directory WITHOUT modifying $LUNCH_ROOT/staging/current.
#   - Rollout + internal smoke + (when enabled) Tunnel readiness & external HTTPS smoke + atomic promotion
#     are covered by ONE unified failure/rollback handler.
#   - Failed candidate handling (via deploy/release_manager.py):
#       * Pre-rollout failure: removes candidate directory.
#       * Post-rollout failure + rollback SUCCEEDED: renames candidate to `failed-rel-*` (retaining latest 2).
#       * Post-rollout failure + rollback FAILED or no previous release: leaves candidate IN PLACE at its
#         original `rel-*` path with a `.failed-release` marker so running container bind mounts stay intact.
#   - validate_release_dir, preflight, and image/config loading all reject `.failed-release` and `failed-rel-*`.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE_TOOL="$REPO_ROOT/scripts/ops/env_file.py"
BACKUP_CONFIG_SH="$REPO_ROOT/scripts/ops/backup_config.sh"
VERIFY_BACKUP_PY="$REPO_ROOT/scripts/backup/verify_backup_artifact.py"
FLYWAY_SQL_FILE="$SCRIPT_DIR/sql/flyway-latest-version.sql"
VERIFY_GRANTS_PY="$SCRIPT_DIR/verify_db_grants.py"
RELEASE_MANAGER="$SCRIPT_DIR/release_manager.py"
STAGING_RUNTIME="$SCRIPT_DIR/staging_runtime.sh"
cd "$SCRIPT_DIR"

for req_helper in "$ENV_FILE_TOOL" "$BACKUP_CONFIG_SH" "$VERIFY_BACKUP_PY" "$FLYWAY_SQL_FILE" "$VERIFY_GRANTS_PY" "$RELEASE_MANAGER" "$STAGING_RUNTIME"; do
  [[ -r "$req_helper" ]] || { echo "ERROR: Missing required deployment helper: $req_helper" >&2; exit 2; }
done

# Reject any test-only environment variables before ANY Docker or backup operation (astra-R4-P1-3).
# shellcheck source=deploy/staging_runtime.sh
source "$STAGING_RUNTIME"
reject_staging_test_env_vars || exit 2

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
  python3 "$ENV_FILE_TOOL" get "$file" "$key"
}

read_env_opt() {
  local file="$1" key="$2"
  python3 "$ENV_FILE_TOOL" get-optional "$file" "$key"
}

parse_mem_mib() {
  local raw
  raw="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" || return 1
  if [[ "$raw" =~ ^([0-9]+)(mb|m)$ ]]; then
    echo "${BASH_REMATCH[1]}"
  elif [[ "$raw" =~ ^([0-9]+)(gb|g)$ ]]; then
    echo $(( BASH_REMATCH[1] * 1024 ))
  else
    echo "Unsupported memory unit: $1" >&2
    return 1
  fi
}

# Safe allowlist parser for host.env (strict env_file.py syntax + allowlist; never executes shell code).
HOST_ENV_ALLOWLIST="MYSQL_MEM_LIMIT,MYSQL_INNODB_BUFFER_POOL_SIZE,MYSQL_MAX_CONNECTIONS,REDIS_MEM_LIMIT,REDIS_MAXMEMORY,API_MEM_LIMIT,AI_MEM_LIMIT,WEB_MEM_LIMIT,CLOUDFLARED_MEM_LIMIT,LUNCH_EDGE_NETWORK,LUNCH_ENV_NAME"
load_host_env() {
  local file="$1"
  check_env_perms "$file"
  local dump line key val
  dump="$(python3 "$ENV_FILE_TOOL" dump-allowlist --allow-keys "$HOST_ENV_ALLOWLIST" "$file")"
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    [[ "$val" =~ ^[A-Za-z0-9._-]+$ ]] || {
      echo "Refusing unsafe value for $key in $(basename "$file")" >&2
      exit 3
    }
    export "${key}=${val}"
  done <<< "$dump"
}

validate_release_dir() {
  local dir="$1"
  python3 "$RELEASE_MANAGER" validate "$dir"
}

load_release_images() {
  local dir="$1"
  validate_release_dir "$dir" || return 1
  API_IMAGE="$(read_env_val "$dir/images.env" API_IMAGE)" || return 1
  AI_IMAGE="$(read_env_val "$dir/images.env" AI_IMAGE)" || return 1
  WEB_IMAGE="$(read_env_val "$dir/images.env" WEB_IMAGE)" || return 1
  export API_IMAGE AI_IMAGE WEB_IMAGE
  validate_image_refs
}

validate_image_refs

root="${LUNCH_ROOT:-/opt/large-lunch}"
export LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$root/env}"
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
RELEASES_DIR="$root/staging/releases"
CURRENT_LINK="$root/staging/current"
PREVIOUS_LINK="$root/staging/previous"
DB_OPS_LOCK_FILE="${LUNCH_DB_OPS_LOCK:-$root/staging/db-ops.lock}"

mkdir -p "$root/backups" "$root/staging" "$RELEASES_DIR" "$root/logs"

# Host-side mutual exclusion lock preventing overlapping deploys.
LOCK_FILE="$root/staging/deploy.lock"
if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK_FILE"
  flock -n 9 || { echo "ERROR: Another deployment is already running ($LOCK_FILE)." >&2; exit 4; }
elif [[ "$(uname -s)" == "Linux" ]]; then
  echo "ERROR: flock is required on Linux hosts to prevent overlapping deployments." >&2
  exit 4
fi

if [[ -e "$LUNCH_ENV_DIR/host.env" ]]; then
  load_host_env "$LUNCH_ENV_DIR/host.env"
fi

# Re-verify image digests after host.env load (defense in depth).
validate_image_refs

# Verify strict 600/400 permissions, owner, AND strict KEY=VALUE syntax (no quotes, '$', 'export', duplicates)
# on ALL required and optional env files before reading any value or invoking Docker Compose.
for file in mysql redis migration api ai; do
  env_path="$LUNCH_ENV_DIR/$file.env"
  test -s "$env_path" || { echo "Missing or empty env file: $env_path" >&2; exit 3; }
  check_env_perms "$env_path"
  python3 "$ENV_FILE_TOOL" check "$env_path"
done
for opt in backup backup-db monitor-db tunnel; do
  opt_path="$LUNCH_ENV_DIR/$opt.env"
  if [[ -e "$opt_path" ]]; then
    check_env_perms "$opt_path"
    python3 "$ENV_FILE_TOOL" check "$opt_path"
  fi
done

# Validate REDIS_MAXMEMORY stays strictly below REDIS_MEM_LIMIT (leaves >= 32 MiB headroom for AOF/allocator).
redis_lim_mib="$(parse_mem_mib "${REDIS_MEM_LIMIT:-256m}")"
redis_max_mib="$(parse_mem_mib "${REDIS_MAXMEMORY:-192mb}")"
if (( redis_max_mib + 32 > redis_lim_mib )); then
  echo "ERROR: REDIS_MAXMEMORY (${REDIS_MAXMEMORY:-192mb}) must be at least 32 MiB below REDIS_MEM_LIMIT (${REDIS_MEM_LIMIT:-256m}) so noeviction triggers before OOM killer." >&2
  exit 3
fi

# Cross-file credential & DB target consistency checks (including backup-db.env and monitor-db.env).
mysql_db="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_DATABASE)"
mig_db="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_NAME)"
mig_user="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_MIGRATION_USER)"
mig_pass="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_MIGRATION_PASSWORD)"
mig_port="$(read_env_opt "$LUNCH_ENV_DIR/migration.env" DB_PORT)"
api_db="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_NAME)"
api_port="$(read_env_opt "$LUNCH_ENV_DIR/api.env" DB_PORT)"
if [[ -n "$mig_port" && "$mig_port" != "3306" ]]; then
  echo "ERROR: DB_PORT in migration.env must be 3306 (or omitted) in staging." >&2
  exit 3
fi
if [[ -n "$api_port" && "$api_port" != "3306" ]]; then
  echo "ERROR: DB_PORT in api.env must be 3306 (or omitted) in staging." >&2
  exit 3
fi
[[ "$mysql_db" == "$mig_db" && "$mysql_db" == "$api_db" ]] || {
  echo "ERROR: DB_NAME mismatch across mysql.env, migration.env, and api.env." >&2; exit 3
}
if [[ -s "$LUNCH_ENV_DIR/backup-db.env" ]]; then
  backup_db="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_NAME)"
  [[ "$backup_db" == "$mysql_db" ]] || {
    echo "ERROR: DB_NAME mismatch between backup-db.env ($backup_db) and mysql.env ($mysql_db); pre-deploy backup would target the wrong database." >&2
    exit 3
  }
elif [[ "${BACKUP_ALLOW_ROOT_FALLBACK:-false}" != "true" ]]; then
  echo "ERROR: Missing $LUNCH_ENV_DIR/backup-db.env required for pre-deploy backup (run bootstrap-vps.sh + init-db-users.sh first)." >&2
  exit 3
fi
if [[ -s "$LUNCH_ENV_DIR/monitor-db.env" ]]; then
  mon_db="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_NAME)"
  [[ "$mon_db" == "$mysql_db" ]] || {
    echo "ERROR: DB_NAME mismatch between monitor-db.env ($mon_db) and mysql.env ($mysql_db)." >&2
    exit 3
  }
fi

redis_pw="$(read_env_val "$LUNCH_ENV_DIR/redis.env" REDIS_PASSWORD)"
api_redis_pw="$(read_env_opt "$LUNCH_ENV_DIR/api.env" REDIS_PASSWORD)"
[[ -n "$redis_pw" && "$redis_pw" == "$api_redis_pw" ]] || {
  echo "ERROR: REDIS_PASSWORD missing or mismatched between redis.env and api.env." >&2; exit 3
}

# Pre-flight Tunnel readiness config validation (fail closed before backup/migration if Tunnel is enabled without public probe URL).
TUNNEL_ENABLED=false
PUBLIC_HEALTH_URL="${STAGING_PUBLIC_HEALTH_URL:-}"
if [[ -s "$LUNCH_ENV_DIR/tunnel.env" ]]; then
  TUNNEL_ENABLED=true
  if [[ -z "$PUBLIC_HEALTH_URL" ]]; then
    PUBLIC_HEALTH_URL="$(read_env_opt "$LUNCH_ENV_DIR/tunnel.env" STAGING_PUBLIC_HEALTH_URL)"
  fi
  if [[ -z "$PUBLIC_HEALTH_URL" ]] || [[ ! "$PUBLIC_HEALTH_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/healthz$ ]] \
     || grep -Eqi '(localhost|127\.0\.0\.1|example\.com|example\.test|PHASE2_REPLACE|CHANGE_ME)' <<< "$PUBLIC_HEALTH_URL"; then
    echo "ERROR: tunnel.env is enabled, so STAGING_PUBLIC_HEALTH_URL must be set to a real https://<host>/healthz URL (env or tunnel.env) to verify end-to-end Tunnel readiness." >&2
    exit 3
  fi
fi

# Legacy upgrade safety guards (MySQL + Redis volumes, legacy nginx proxy).
check_volume_guard() {
  local svc="$1" target_vol="$2" legacy_vol="$3" allow_coexist="$4"
  local has_target=false has_legacy=false
  docker volume inspect "$target_vol" >/dev/null 2>&1 && has_target=true
  docker volume inspect "$legacy_vol" >/dev/null 2>&1 && has_legacy=true
  if [[ "$has_legacy" == "true" && "$has_target" == "false" ]]; then
    echo "ERROR: Legacy $svc volume '$legacy_vol' detected while target volume '$target_vol' does not exist." >&2
    echo "       Aborting to avoid booting an empty $svc volume. Follow docs/staging-deployment/lld-neon.md §5." >&2
    exit 5
  fi
  if [[ "$has_legacy" == "true" && "$has_target" == "true" && "$allow_coexist" != "true" ]]; then
    echo "ERROR: Both legacy $svc volume '$legacy_vol' and target volume '$target_vol' exist." >&2
    echo "       Verify '$target_vol' contains the migrated data and remove/archive '$legacy_vol' (or set explicit coexist acknowledgement after verification per docs/staging-deployment/lld-neon.md §5)." >&2
    exit 5
  fi
}

check_volume_guard "MySQL" "${LUNCH_ENV_NAME:-llm-staging}-mysql-data" "${COMPOSE_PROJECT}_mysql-data" "${ALLOW_LEGACY_MYSQL_VOLUME_COEXIST:-false}"
check_volume_guard "Redis" "${LUNCH_ENV_NAME:-llm-staging}-redis-data" "${COMPOSE_PROJECT}_redis-data" "${ALLOW_LEGACY_REDIS_VOLUME_COEXIST:-false}"

if docker ps -a --filter "label=com.docker.compose.project=${COMPOSE_PROJECT}" --filter "label=com.docker.compose.service=nginx" --format '{{.ID}}' | grep -q .; then
  echo "ERROR: Legacy 'nginx' container detected in project '${COMPOSE_PROJECT}' (conflicts with fixed proxy IP 172.30.83.2)." >&2
  echo "       Follow the one-time legacy proxy upgrade runbook in docs/staging-deployment/lld-neon.md §5 before deploying." >&2
  exit 5
fi

# Pre-flight validation of BOTH `current` and `previous` symlinks BEFORE touching or staging anything.
PREV_RELEASE_DIR="$(python3 "$RELEASE_MANAGER" preflight --staging-dir "$root/staging")"

# Stage candidate release in an immutable release directory BEFORE touching anything in $CURRENT_LINK.
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CANDIDATE_DIR="$(mktemp -d "$RELEASES_DIR/rel-${STAMP}.XXXXXXXX")"
DEPLOY_LOG_FILE="$root/logs/deploy-rollback.log"
PROMOTED=false
PROMOTION_STARTED=false
PRIOR_PREVIOUS_TARGET=""
ROLLOUT_STARTED=false
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
handle_failed_candidate_hook() {
  local rs="$1" rb="$2"
  python3 "$RELEASE_MANAGER" handle-failure \
    --staging-dir "$root/staging" \
    --candidate-dir "$CANDIDATE_DIR" \
    --rollout-started "$rs" \
    --rollback-succeeded "$rb"
}
clear_deploy_in_progress() {
  python3 "$RELEASE_MANAGER" clear-in-progress --staging-dir "$root/staging" --candidate-dir "$CANDIDATE_DIR"
}
run_reconcile_promotion() {
  local reconcile_args=(--staging-dir "$root/staging" --candidate-dir "$CANDIDATE_DIR")
  if [[ -n "${PREV_RELEASE_DIR:-}" ]]; then
    reconcile_args+=(--prev-release-dir "$PREV_RELEASE_DIR")
  fi
  if [[ -n "${PRIOR_PREVIOUS_TARGET:-}" ]]; then
    reconcile_args+=(--prior-previous-target "$PRIOR_PREVIOUS_TARGET")
  fi
  python3 "$RELEASE_MANAGER" reconcile-promotion "${reconcile_args[@]}"
}
init_deploy_traps

# Validate api.env + ai.env with full AuthSettings.java/SMTP parity AND generate cors-origins.conf from the same normalized origin list.
python3 "$REPO_ROOT/scripts/ops/validate_staging_env.py" \
  --api-env "$LUNCH_ENV_DIR/api.env" \
  --ai-env "$LUNCH_ENV_DIR/ai.env" \
  --write-cors-conf "$CANDIDATE_DIR/cors-origins.conf"

install -m 600 compose.staging.yaml "$CANDIDATE_DIR/compose.staging.yaml"
install -m 644 nginx.conf "$CANDIDATE_DIR/nginx.conf"
install -m 644 ../apps/web/deploy/security-headers.conf "$CANDIDATE_DIR/security-headers.conf"
{
  printf 'API_IMAGE=%s\n' "$API_IMAGE"
  printf 'AI_IMAGE=%s\n' "$AI_IMAGE"
  printf 'WEB_IMAGE=%s\n' "$WEB_IMAGE"
} > "$CANDIDATE_DIR/images.env"
chmod 600 "$CANDIDATE_DIR/images.env"
validate_release_dir "$CANDIDATE_DIR"

# Pre-rollout validation, pull, DB/Redis startup, pre-deploy backup, migration, and grant verification
# all execute against $CANDIDATE_DIR WITHOUT modifying $CURRENT_LINK.
cand_stack=(docker compose -p "$COMPOSE_PROJECT" -f "$CANDIDATE_DIR/compose.staging.yaml")

"${cand_stack[@]}" config --quiet
"${cand_stack[@]}" pull api ai web
"${cand_stack[@]}" up -d --wait --wait-timeout 180 mysql redis

# Canonical Flyway version query from single source of truth.
FLYWAY_VERSION_SQL="$(tr -d '\n' < "$FLYWAY_SQL_FILE")"
[[ -n "$FLYWAY_VERSION_SQL" ]] || { echo "ERROR: Empty Flyway SQL file: $FLYWAY_SQL_FILE" >&2; exit 2; }

# Record pre-migration Flyway version (non-fatal on fresh empty DB).
pre_flyway="$(FW_SQL="${FLYWAY_VERSION_SQL};" TARGET_DB="$mysql_db" "${cand_stack[@]}" exec -T -e FW_SQL -e TARGET_DB mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$TARGET_DB" -e "$FW_SQL"' 2>/dev/null || echo "NONE")"
echo "Pre-migration Flyway version: ${pre_flyway}"

# Encrypted, checksum-verified pre-deploy backup targeting verified DB_NAME (never touches scheduled backup status).
# Generates a unique per-run ID and independently verifies latest-pre-success.json, archive, .sha256, and .meta.json
# before allowing Flyway migration to proceed (astra-R4-P1-3).
PRE_BACKUP_RUN_ID="$(python3 -c 'import secrets; print("pre-" + secrets.token_hex(16))')"
PRE_BACKUP_DIR="$(
  # shellcheck source=scripts/ops/backup_config.sh
  source "$BACKUP_CONFIG_SH"
  resolve_backup_config "$ENV_FILE_TOOL" "$root" "$LUNCH_ENV_DIR"
  printf '%s\n' "$BACKUP_DIR"
)"
LUNCH_ROOT="$root" \
LUNCH_ENV_DIR="$LUNCH_ENV_DIR" \
LUNCH_COMPOSE_PROJECT="$COMPOSE_PROJECT" \
LUNCH_COMPOSE_FILE="$CANDIDATE_DIR/compose.staging.yaml" \
LUNCH_DB_OPS_LOCK="$DB_OPS_LOCK_FILE" \
EXPECTED_BACKUP_DB_NAME="$mysql_db" \
BACKUP_PREFIX="pre" \
BACKUP_SKIP_R2="${PRE_DEPLOY_SKIP_R2:-true}" \
  bash "$REPO_ROOT/scripts/backup/backup-mysql.sh" --run-id "$PRE_BACKUP_RUN_ID"

python3 "$VERIFY_BACKUP_PY" \
  --backup-dir "$PRE_BACKUP_DIR" \
  --status-file "$PRE_BACKUP_DIR/latest-pre-success.json" \
  --expected-run-id "$PRE_BACKUP_RUN_ID" \
  --expected-db "$mysql_db"

# Run one-shot Flyway migration under shared DB ops lock so scheduled backups cannot collide with DDL.
# Verify post-connect SELECT DATABASE() via migration credentials before running Flyway.
run_migration() {
  local mig_actual_db
  mig_actual_db="$(MIG_USER="$mig_user" MIG_PASS="$mig_pass" MIG_DB="$mig_db" \
    "${cand_stack[@]}" exec -T -e MIG_USER -e MIG_PASS -e MIG_DB mysql sh -ec \
    'MYSQL_PWD="$MIG_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$MIG_USER" -N -B "$MIG_DB" -e "SELECT DATABASE();"')"
  if [[ "$mig_actual_db" != "$mysql_db" ]]; then
    echo "ERROR: Migrator connection SELECT DATABASE() returned '${mig_actual_db}', expected '${mysql_db}'." >&2
    return 3
  fi
  "${cand_stack[@]}" run --rm --no-deps migration
}
if command -v flock >/dev/null 2>&1; then
  (
    exec 8>"$DB_OPS_LOCK_FILE"
    flock -w 300 8 || { echo "ERROR: Timed out waiting for DB ops lock ($DB_OPS_LOCK_FILE) before migration." >&2; exit 4; }
    run_migration
  )
elif [[ "$(uname -s)" == "Linux" ]]; then
  echo "ERROR: flock is required on Linux hosts for DB ops mutual exclusion." >&2
  exit 4
else
  run_migration
fi

failed_mig="$(TARGET_DB="$mysql_db" "${cand_stack[@]}" exec -T -e TARGET_DB mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$TARGET_DB" -e "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;"')"
if [[ "$failed_mig" != "0" ]]; then
  echo "ERROR: Flyway reports $failed_mig failed migration(s). Active release '$CURRENT_LINK' was NOT modified. Freeze writes and follow partial-migration runbook in docs/staging-deployment/hld-neon.md." >&2
  exit 1
fi
post_flyway="$(FW_SQL="${FLYWAY_VERSION_SQL};" TARGET_DB="$mysql_db" "${cand_stack[@]}" exec -T -e FW_SQL -e TARGET_DB mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$TARGET_DB" -e "$FW_SQL"')"
echo "Post-migration Flyway version: ${post_flyway} (was: ${pre_flyway})"

# Verify llm_app holds EXACTLY the required per-table privileges from deploy/db-app-grants.json
# via the shared deploy/verify_db_grants.py verifier (strict CURRENT_USER(), global/dynamic/schema/table/column,
# and root-perspective role_edges/default_roles checks) before rolling out new images.
verify_app_table_grants() {
  local grants_file="$SCRIPT_DIR/db-app-grants.json"
  [[ -r "$grants_file" ]] || { echo "ERROR: Missing readable grants manifest: $grants_file" >&2; exit 3; }

  local app_user app_pass bak_user mon_user grantee
  local self_cur self_u self_s self_t self_c
  local root_u root_s root_t root_c root_gg root_re root_dr root_mu
  local managed_users_csv managed_users_sql u
  local managed_users_arr=()
  app_user="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_USER)"
  app_pass="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_PASSWORD)"
  [[ "$api_db" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_NAME: $api_db" >&2; exit 3; }
  [[ "$mig_user" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_MIGRATION_USER: $mig_user" >&2; exit 3; }
  [[ "$app_user" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_APP_USER: $app_user" >&2; exit 3; }
  [[ -n "$app_pass" ]] || { echo "ERROR: Empty DB_APP_PASSWORD in api.env" >&2; exit 3; }
  managed_users_arr=("$mig_user" "$app_user")
  if [[ -s "$LUNCH_ENV_DIR/backup-db.env" ]]; then
    bak_user="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_BACKUP_USER)"
    [[ "$bak_user" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_BACKUP_USER: $bak_user" >&2; exit 3; }
    managed_users_arr+=("$bak_user")
  fi
  if [[ -s "$LUNCH_ENV_DIR/monitor-db.env" ]]; then
    mon_user="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_MONITOR_USER)"
    [[ "$mon_user" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_MONITOR_USER: $mon_user" >&2; exit 3; }
    managed_users_arr+=("$mon_user")
  fi
  managed_users_csv=""
  managed_users_sql=""
  for u in "${managed_users_arr[@]}"; do
    managed_users_csv="${managed_users_csv:+${managed_users_csv},}${u}"
    managed_users_sql="${managed_users_sql:+${managed_users_sql}, }'${u}'"
  done

  run_app_sql() {
    local sql="$1"
    CHECK_USER="$app_user" CHECK_PASS="$app_pass" CHECK_SQL="$sql" \
      "${cand_stack[@]}" exec -T -e CHECK_USER -e CHECK_PASS -e CHECK_SQL mysql sh -ec \
      'MYSQL_PWD="$CHECK_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$CHECK_USER" -N -B -r -e "$CHECK_SQL"'
  }

  run_root_sql() {
    local sql="$1"
    CHECK_SQL="$sql" \
      "${cand_stack[@]}" exec -T -e CHECK_SQL mysql sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B -r -e "$CHECK_SQL"'
  }

  grantee="'''${app_user}''@''%'''"
  self_cur="$(run_app_sql "SELECT CURRENT_USER();")"
  self_u="$(run_app_sql "SELECT PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.USER_PRIVILEGES;")"
  self_s="$(run_app_sql "SELECT TABLE_SCHEMA, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES;")"
  self_t="$(run_app_sql "SELECT TABLE_SCHEMA, TABLE_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES;")"
  self_c="$(run_app_sql "SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.COLUMN_PRIVILEGES;")"

  root_u="$(run_root_sql "SELECT PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.USER_PRIVILEGES WHERE GRANTEE = ${grantee};")"
  root_s="$(run_root_sql "SELECT TABLE_SCHEMA, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE = ${grantee};")"
  root_t="$(run_root_sql "SELECT TABLE_SCHEMA, TABLE_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES WHERE GRANTEE = ${grantee};")"
  root_c="$(run_root_sql "SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.COLUMN_PRIVILEGES WHERE GRANTEE = ${grantee};")"
  root_gg="$(run_root_sql "SELECT PRIV, WITH_GRANT_OPTION FROM mysql.global_grants WHERE USER = '${app_user}' AND HOST = '%';")"
  root_re="$(run_root_sql "SELECT FROM_USER, FROM_HOST, WITH_ADMIN_OPTION FROM mysql.role_edges WHERE TO_USER = '${app_user}' AND TO_HOST = '%';")"
  root_dr="$(run_root_sql "SELECT DEFAULT_ROLE_USER, DEFAULT_ROLE_HOST FROM mysql.default_roles WHERE USER = '${app_user}' AND HOST = '%';")"
  root_mu="$(run_root_sql "SELECT user, host FROM mysql.user WHERE user = '' OR user IN (${managed_users_sql});")"

  if ! SELF_CURRENT_USER="$self_cur" \
       SELF_USER_PRIVS="$self_u" \
       SELF_SCHEMA_PRIVS="$self_s" \
       SELF_TABLE_PRIVS="$self_t" \
       SELF_COL_PRIVS="$self_c" \
       ROOT_USER_PRIVS="$root_u" \
       ROOT_SCHEMA_PRIVS="$root_s" \
       ROOT_TABLE_PRIVS="$root_t" \
       ROOT_COL_PRIVS="$root_c" \
       ROOT_GLOBAL_GRANTS="$root_gg" \
       ROOT_ROLE_EDGES="$root_re" \
       ROOT_DEFAULT_ROLES="$root_dr" \
       ROOT_MYSQL_USERS="$root_mu" \
       python3 "$VERIFY_GRANTS_PY" \
         --role app \
         --user "$app_user" \
         --host "%" \
         --db-name "$api_db" \
         --grants-file "$grants_file" \
         --apply-table-grants true \
         --managed-users "$managed_users_csv"; then
    echo "Aborting before rollout (active release untouched). After Owner approval (workflow 7.2), run: deploy/init-db-users.sh --phase post-migrate" >&2
    exit 1
  fi
}
verify_app_table_grants

# IMPORTANT: verify_tunnel_ready and rollout are invoked inside `if ! rollout ...`, where bash disables `set -e`.
# Every single command inside both functions MUST explicitly check its exit code via `&&` or `|| return 1`.
verify_tunnel_ready() {
  local rel_dir="$1"
  local rel_stack=(docker compose -p "$COMPOSE_PROJECT" -f "$rel_dir/compose.staging.yaml")
  local cid status restarts_before restarts_after public_base http_code ok i

  [[ -n "$PUBLIC_HEALTH_URL" ]] || { echo "ERROR: STAGING_PUBLIC_HEALTH_URL is required when tunnel.env is enabled." >&2; return 1; }

  "${rel_stack[@]}" --profile tunnel up -d --force-recreate --no-deps cloudflared || {
    echo "ERROR: Failed to start/recreate cloudflared container." >&2
    return 1
  }
  cid="$("${rel_stack[@]}" --profile tunnel ps -q cloudflared | head -n 1)" || return 1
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

  ok=false
  for i in $(seq 1 12); do
    if curl -fsS -m 5 "$PUBLIC_HEALTH_URL" | grep -q '^ok$'; then
      ok=true
      break
    fi
    sleep 5
  done
  [[ "$ok" == "true" ]] || { echo "ERROR: External HTTPS /healthz probe failed: $PUBLIC_HEALTH_URL" >&2; return 1; }

  public_base="${PUBLIC_HEALTH_URL%/healthz}"
  curl -fsS -m 10 "${public_base}/api/v1/restaurants" | grep -q '"code":"OK"' || {
    echo "ERROR: External HTTPS /api/v1/restaurants probe failed via Tunnel (${public_base})." >&2
    return 1
  }
  http_code="$(curl -sS -o /dev/null -w '%{http_code}' -m 10 "${public_base}/actuator/health" || echo 000)"
  [[ "$http_code" == "404" ]] || {
    echo "ERROR: External HTTPS /actuator/health expected 404 via Tunnel, got HTTP ${http_code}." >&2
    return 1
  }
  return 0
}

rollout() {
  local rel_dir="$1"
  local rel_stack=(docker compose -p "$COMPOSE_PROJECT" -f "$rel_dir/compose.staging.yaml")
  "${rel_stack[@]}" up -d --wait --wait-timeout 180 --no-deps ai api &&
  "${rel_stack[@]}" up -d --wait --wait-timeout 90 --force-recreate --no-deps web &&
  "${rel_stack[@]}" exec -T web sh -ec '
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
  if [[ "$TUNNEL_ENABLED" == "true" ]]; then
    verify_tunnel_ready "$rel_dir"
  fi
}

do_rollback() {
  if [[ -n "$PREV_RELEASE_DIR" ]]; then
    echo "Rollout/promotion failed; rolling application images AND paired configs back to complete previous release '$PREV_RELEASE_DIR'." >&2
    if ! load_release_images "$PREV_RELEASE_DIR"; then
      echo "ERROR: Previous release '$PREV_RELEASE_DIR' failed completeness check; refusing partial rollback." >&2
      return 1
    fi
    if rollout "$PREV_RELEASE_DIR"; then
      ROLLBACK_SUCCEEDED=true
      return 0
    else
      echo "ERROR: Rollback rollout to '$PREV_RELEASE_DIR' also failed!" >&2
      return 1
    fi
  else
    echo "Rollout/promotion failed and no prior verified release exists to roll back to." >&2
    return 1
  fi
}

# Unified rollout + promotion failure handling with persistent in-progress marker (astra-R4-P1-1, P1-2).
mark_args=(--staging-dir "$root/staging" --candidate-dir "$CANDIDATE_DIR")
if [[ -n "$PREV_RELEASE_DIR" ]]; then
  mark_args+=(--prev-release-dir "$PREV_RELEASE_DIR")
fi
python3 "$RELEASE_MANAGER" mark-in-progress "${mark_args[@]}"

ROLLOUT_STARTED=true
if ! rollout "$CANDIDATE_DIR"; then
  attempt_rollback_once || true
  exit 1
fi

PRIOR_PREVIOUS_TARGET="$(readlink "$PREVIOUS_LINK" 2>/dev/null || true)"
promote_args=(--staging-dir "$root/staging" --candidate-dir "$CANDIDATE_DIR")
if [[ -n "$PREV_RELEASE_DIR" ]]; then
  promote_args+=(--prev-release-dir "$PREV_RELEASE_DIR")
fi
PROMOTION_STARTED=true
if ! python3 "$RELEASE_MANAGER" promote "${promote_args[@]}"; then
  reconcile_rc=0
  reconcile_state="$(run_reconcile_promotion)" || reconcile_rc=$?
  if (( reconcile_rc == 0 )) && [[ "$reconcile_state" == "promoted" ]]; then
    echo "WARNING: promote returned non-zero, but 'current' already points to candidate release; continuing as promoted." >&2
    PROMOTED=true
    clear_deploy_in_progress_once
  elif (( reconcile_rc == 0 )) && [[ "$reconcile_state" == "not_promoted" ]]; then
    echo "ERROR: Atomic release promotion failed before commit point (symlinks restored); rolling back running stack to previous release." >&2
    attempt_rollback_once || true
    exit 1
  else
    echo "ERROR: Atomic release promotion failed AND link reconciliation failed (rc=${reconcile_rc}); treating as rollback failure (manual repair required)." >&2
    ROLLBACK_ATTEMPTED=true
    ROLLBACK_SUCCEEDED=false
    exit 1
  fi
else
  PROMOTED=true
  clear_deploy_in_progress_once
fi

python3 "$RELEASE_MANAGER" prune --staging-dir "$root/staging" --promoted-release "$CANDIDATE_DIR"

echo "OK: Promoted verified release 'releases/$(basename "$CANDIDATE_DIR")' atomically to '${CURRENT_LINK}'."

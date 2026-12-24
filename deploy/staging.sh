#!/usr/bin/env bash
# Executed on the protected staging host. Never consume the job's workspace as durable storage.
# Release model:
#   - Every candidate release is staged in its own immutable directory under $LUNCH_ROOT/staging/releases/rel-...
#     containing ALL 4 config files (compose.staging.yaml, nginx.conf, security-headers.conf, cors-origins.conf)
#     AND the 3 pinned image digests (images.env).
#   - All pre-rollout steps (config check, pull, mysql/redis startup, pre-deploy backup, Flyway migration,
#     exact llm_app grant verification) execute against the candidate directory WITHOUT modifying $LUNCH_ROOT/staging/current.
#   - Only after rollout + internal smoke + (when enabled) Tunnel readiness & external HTTPS smoke succeed
#     does this script atomically switch $LUNCH_ROOT/staging/current in ONE rename(2) syscall while preserving
#     $LUNCH_ROOT/staging/previous pointing to the prior complete release.
#   - Pre-rollout failures remove the candidate directory; failures after rollout starts rename the candidate
#     to $LUNCH_ROOT/staging/releases/failed-rel-* (retaining the latest 2) so mounted configs stay inspectable.
#   - current/previous never point to failed-rel-*; validate_release_dir rejects non-rel-* / failed-rel-* dirs.
#   - Rollback validates release completeness and refuses incomplete records.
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

# Validate that a release directory is a normal rel-* dir (never failed-rel-*) with all 4 paired configs + 3-digest images.env.
validate_release_dir() {
  local dir="$1"
  [[ -d "$dir" ]] || { echo "ERROR: Release directory missing: $dir" >&2; return 1; }
  local base
  base="$(basename "$dir")"
  if [[ "$base" == failed-rel-* || "$base" != rel-* ]]; then
    echo "ERROR: Refusing failed or non-release directory '$dir' (expected rel-*)." >&2
    return 1
  fi
  local f
  for f in compose.staging.yaml nginx.conf security-headers.conf cors-origins.conf images.env; do
    [[ -s "$dir/$f" ]] || { echo "ERROR: Incomplete release directory '$dir' (missing $f)." >&2; return 1; }
  done
  local api_ref ai_ref web_ref
  api_ref="$(read_env_val "$dir/images.env" API_IMAGE 2>/dev/null || true)"
  ai_ref="$(read_env_val "$dir/images.env" AI_IMAGE 2>/dev/null || true)"
  web_ref="$(read_env_val "$dir/images.env" WEB_IMAGE 2>/dev/null || true)"
  (
    API_IMAGE="$api_ref" AI_IMAGE="$ai_ref" WEB_IMAGE="$web_ref" validate_image_refs
  ) || {
    echo "ERROR: Incomplete or invalid images.env in release directory '$dir'." >&2
    return 1
  }
}

load_release_images() {
  local dir="$1"
  validate_release_dir "$dir" || return 1
  API_IMAGE="$(read_env_val "$dir/images.env" API_IMAGE)"
  AI_IMAGE="$(read_env_val "$dir/images.env" AI_IMAGE)"
  WEB_IMAGE="$(read_env_val "$dir/images.env" WEB_IMAGE)"
  export API_IMAGE AI_IMAGE WEB_IMAGE
  validate_image_refs
}

# Atomically replace a symlink via a single POSIX rename(2) (os.replace) without dereferencing directory symlinks.
atomic_symlink() {
  local target="$1" link_path="$2"
  python3 - "$target" "$link_path" <<'INNER_PY'
import os, secrets, sys
target, link_path = sys.argv[1:3]
parent = os.path.dirname(link_path) or "."
tmp_link = os.path.join(parent, f".{os.path.basename(link_path)}.tmp.{secrets.token_hex(6)}")
os.symlink(target, tmp_link)
try:
    os.replace(tmp_link, link_path)
except Exception:
    if os.path.lexists(tmp_link):
        os.unlink(tmp_link)
    raise
INNER_PY
}

validate_image_refs

root="${LUNCH_ROOT:-/opt/large-lunch}"
export LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$root/env}"
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
RELEASES_DIR="$root/staging/releases"
CURRENT_LINK="$root/staging/current"
PREVIOUS_LINK="$root/staging/previous"
DB_OPS_LOCK_FILE="${LUNCH_DB_OPS_LOCK:-$root/staging/db-ops.lock}"

mkdir -p "$root/backups" "$root/staging" "$RELEASES_DIR"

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

# Verify strict 600/400 permissions + owner on all required and optional env files.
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

# Cross-file credential & DB target consistency checks (including backup-db.env and monitor-db.env).
mysql_db="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_DATABASE)"
mig_db="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_NAME)"
api_db="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_NAME)"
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
api_redis_pw="$(read_env_val "$LUNCH_ENV_DIR/api.env" REDIS_PASSWORD 2>/dev/null || true)"
[[ -n "$redis_pw" && "$redis_pw" == "$api_redis_pw" ]] || {
  echo "ERROR: REDIS_PASSWORD missing or mismatched between redis.env and api.env." >&2; exit 3
}

# Pre-flight Tunnel readiness config validation (fail closed before backup/migration if Tunnel is enabled without public probe URL).
TUNNEL_ENABLED=false
PUBLIC_HEALTH_URL="${STAGING_PUBLIC_HEALTH_URL:-}"
if [[ -s "$LUNCH_ENV_DIR/tunnel.env" ]]; then
  TUNNEL_ENABLED=true
  if [[ -z "$PUBLIC_HEALTH_URL" ]]; then
    PUBLIC_HEALTH_URL="$(read_env_val "$LUNCH_ENV_DIR/tunnel.env" STAGING_PUBLIC_HEALTH_URL 2>/dev/null || true)"
  fi
  if [[ -z "$PUBLIC_HEALTH_URL" ]] || [[ ! "$PUBLIC_HEALTH_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/healthz$ ]] \
     || grep -Eqi '(localhost|127\.0\.0\.1|example\.com|example\.test|PHASE2_REPLACE|CHANGE_ME)' <<< "$PUBLIC_HEALTH_URL"; then
    echo "ERROR: tunnel.env is enabled, so STAGING_PUBLIC_HEALTH_URL must be set to a real https://<host>/healthz URL (env or tunnel.env) to verify end-to-end Tunnel readiness." >&2
    exit 3
  fi
fi

# Legacy upgrade safety guards (MySQL + Redis volumes, legacy nginx proxy, legacy release records).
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

# Inspect existing active release pointer (fail closed on corrupt/incomplete or unmigrated legacy records).
PREV_RELEASE_DIR=""
if [[ -L "$CURRENT_LINK" || -d "$CURRENT_LINK" ]]; then
  PREV_RELEASE_DIR="$(cd "$CURRENT_LINK" && pwd -P)"
  validate_release_dir "$PREV_RELEASE_DIR" || {
    echo "ERROR: Active release '$CURRENT_LINK' ($PREV_RELEASE_DIR) is incomplete; refusing to deploy until repaired." >&2
    exit 5
  }
elif [[ -e "$root/staging/last-good" || -d "$root/staging/last-good-config" ]]; then
  echo "ERROR: Legacy release record (last-good / last-good-config) detected without atomic 'current' release directory." >&2
  echo "       Migrate or archive legacy release records per docs/staging-deployment/lld-neon.md §5 before deploying." >&2
  exit 5
fi

# Retain at most the 2 newest failed-rel-* directories; never touches normal rel-* releases.
prune_failed_releases() {
  [[ -d "$RELEASES_DIR" ]] || return 0
  python3 - "$RELEASES_DIR" <<'INNER_PY'
import shutil, sys
from pathlib import Path

releases_dir = Path(sys.argv[1])
failed = sorted(
    [d for d in releases_dir.iterdir() if d.is_dir() and d.name.startswith("failed-rel-")],
    key=lambda d: d.name,
    reverse=True,
)
for d in failed[2:]:
    shutil.rmtree(d, ignore_errors=True)
INNER_PY
}

# Stage candidate release in an immutable release directory BEFORE touching anything in $CURRENT_LINK.
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CANDIDATE_DIR="$(mktemp -d "$RELEASES_DIR/rel-${STAMP}.XXXXXXXX")"
PROMOTED=false
ROLLOUT_STARTED=false
cleanup_candidate() {
  if [[ "$PROMOTED" != "true" && -n "${CANDIDATE_DIR:-}" && -d "$CANDIDATE_DIR" ]]; then
    if [[ "$ROLLOUT_STARTED" == "true" ]]; then
      local failed_dir="$RELEASES_DIR/failed-$(basename "$CANDIDATE_DIR")"
      if mv "$CANDIDATE_DIR" "$failed_dir" 2>/dev/null; then
        echo "NOTICE: Preserved failed post-rollout candidate directory at '$failed_dir' (retaining latest 2 failed-rel-*)." >&2
        prune_failed_releases || true
      else
        echo "WARNING: Failed to rename post-rollout candidate directory '$CANDIDATE_DIR' to '$failed_dir'; keeping directory in place." >&2
      fi
    else
      rm -rf "$CANDIDATE_DIR"
    fi
  fi
}
trap cleanup_candidate EXIT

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

# Canonical Flyway version query (ordered by installed_rank, never string MAX(version)).
FLYWAY_VERSION_SQL="SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE');"

# Record pre-migration Flyway version (non-fatal on fresh empty DB).
pre_flyway="$(FW_SQL="$FLYWAY_VERSION_SQL" "${cand_stack[@]}" exec -T -e FW_SQL mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "$FW_SQL"' 2>/dev/null || echo "NONE")"
echo "Pre-migration Flyway version: ${pre_flyway}"

# Encrypted, checksum-verified pre-deploy backup targeting verified DB_NAME (never touches scheduled backup status).
LUNCH_ROOT="$root" \
LUNCH_ENV_DIR="$LUNCH_ENV_DIR" \
LUNCH_COMPOSE_PROJECT="$COMPOSE_PROJECT" \
LUNCH_COMPOSE_FILE="$CANDIDATE_DIR/compose.staging.yaml" \
LUNCH_DB_OPS_LOCK="$DB_OPS_LOCK_FILE" \
EXPECTED_BACKUP_DB_NAME="$mysql_db" \
BACKUP_PREFIX="pre" \
BACKUP_SKIP_R2="${PRE_DEPLOY_SKIP_R2:-true}" \
  bash "$REPO_ROOT/scripts/backup/backup-mysql.sh"

# Run one-shot Flyway migration under shared DB ops lock so scheduled backups cannot collide with DDL.
run_migration() {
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

failed_mig="$("${cand_stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;"')"
if [[ "$failed_mig" != "0" ]]; then
  echo "ERROR: Flyway reports $failed_mig failed migration(s). Active release '$CURRENT_LINK' was NOT modified. Freeze writes and follow partial-migration runbook in docs/staging-deployment/hld-neon.md." >&2
  exit 1
fi
post_flyway="$(FW_SQL="$FLYWAY_VERSION_SQL" "${cand_stack[@]}" exec -T -e FW_SQL mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE" -e "$FW_SQL"')"
echo "Post-migration Flyway version: ${post_flyway} (was: ${pre_flyway})"

# Verify llm_app holds EXACTLY the required per-table privileges from deploy/db-app-grants.json
# (zero missing, zero unexpected table/schema/global grants, zero GRANT OPTION) before rolling out new images.
verify_app_table_grants() {
  local grants_file="$SCRIPT_DIR/db-app-grants.json"
  [[ -r "$grants_file" ]] || { echo "ERROR: Missing readable grants manifest: $grants_file" >&2; exit 3; }

  local app_user app_pass cur_user user_privs schema_privs table_privs
  app_user="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_USER)"
  app_pass="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_PASSWORD)"
  [[ "$api_db" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_NAME: $api_db" >&2; exit 3; }
  [[ "$app_user" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || { echo "ERROR: Invalid DB_APP_USER: $app_user" >&2; exit 3; }
  [[ -n "$app_pass" ]] || { echo "ERROR: Empty DB_APP_PASSWORD in api.env" >&2; exit 3; }

  run_app_sql() {
    local sql="$1"
    CHECK_USER="$app_user" CHECK_PASS="$app_pass" CHECK_SQL="$sql" \
      "${cand_stack[@]}" exec -T -e CHECK_USER -e CHECK_PASS -e CHECK_SQL mysql sh -ec \
      'MYSQL_PWD="$CHECK_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$CHECK_USER" -N -B -r -e "$CHECK_SQL"'
  }

  cur_user="$(run_app_sql "SELECT CURRENT_USER();")"
  user_privs="$(run_app_sql "SELECT PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.USER_PRIVILEGES;")"
  schema_privs="$(run_app_sql "SELECT TABLE_SCHEMA, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES;")"
  table_privs="$(run_app_sql "SELECT TABLE_SCHEMA, TABLE_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES;")"

  CUR_USER="$cur_user" USER_PRIVS="$user_privs" SCHEMA_PRIVS="$schema_privs" TABLE_PRIVS="$table_privs" \
    python3 - "$grants_file" "$app_user" "$api_db" <<'INNER_PY'
import json, os, sys

grants_file, app_user, db_name = sys.argv[1:4]
doc = json.loads(open(grants_file, encoding="utf-8").read())
expected = {tbl: {p.upper() for p in privs} for tbl, privs in doc["grants"].items()}

cur_user = os.environ.get("CUR_USER", "").strip()
if not cur_user.startswith(f"{app_user}@"):
    print(f"ERROR: Unexpected MySQL CURRENT_USER() '{cur_user}' (expected '{app_user}@%')", file=sys.stderr)
    sys.exit(1)

unexpected_global = []
for line in os.environ.get("USER_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 2:
        priv, gr = parts[0].strip().upper(), parts[1].strip().upper()
        if priv != "USAGE" or gr != "NO":
            unexpected_global.append(f"{priv} (grantable={gr})")

unexpected_schema = [ln.strip() for ln in os.environ.get("SCHEMA_PRIVS", "").splitlines() if ln.strip()]

actual: dict[str, set[str]] = {}
unexpected_scope = []
for line in os.environ.get("TABLE_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 4:
        sch, tbl, priv, gr = parts[0].strip(), parts[1].strip(), parts[2].strip().upper(), parts[3].strip().upper()
        if sch != db_name or gr != "NO":
            unexpected_scope.append(f"{sch}.{tbl}:{priv} (grantable={gr})")
        else:
            actual.setdefault(tbl, set()).add(priv)

missing = {}
unexpected_table = {}
for tbl in sorted(set(expected) | set(actual)):
    exp = expected.get(tbl, set())
    act = actual.get(tbl, set())
    if exp - act:
        missing[tbl] = sorted(exp - act)
    if act - exp:
        unexpected_table[tbl] = sorted(act - exp)

if missing or unexpected_table or unexpected_schema or unexpected_global or unexpected_scope:
    print(
        f"ERROR: DB user '{app_user}' effective grants on '{db_name}' do not strictly match {grants_file}:",
        file=sys.stderr,
    )
    for tbl, privs in missing.items():
        print(f"  - MISSING on {tbl}: {', '.join(privs)}", file=sys.stderr)
    for tbl, privs in unexpected_table.items():
        print(f"  - UNEXPECTED on {tbl}: {', '.join(privs)}", file=sys.stderr)
    for item in unexpected_scope:
        print(f"  - UNEXPECTED table scope/grantable: {item}", file=sys.stderr)
    for item in unexpected_schema:
        print(f"  - UNEXPECTED schema privilege: {item}", file=sys.stderr)
    for item in unexpected_global:
        print(f"  - UNEXPECTED global privilege: {item}", file=sys.stderr)
    print(
        "Aborting before rollout (active release untouched). After Owner approval (workflow 7.2), run: deploy/init-db-users.sh --phase post-migrate",
        file=sys.stderr,
    )
    sys.exit(1)

print(f"OK: Verified exact equality of {len(expected)} per-table grants (zero missing/excess/schema/global) for '{app_user}' on '{db_name}'.")
INNER_PY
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

ROLLOUT_STARTED=true
if ! rollout "$CANDIDATE_DIR"; then
  if [[ -n "$PREV_RELEASE_DIR" ]]; then
    echo "Rollout failed; rolling application images AND paired configs back to complete previous release '$PREV_RELEASE_DIR'." >&2
    if ! load_release_images "$PREV_RELEASE_DIR"; then
      echo "ERROR: Previous release '$PREV_RELEASE_DIR' failed completeness check; refusing partial rollback." >&2
      exit 1
    fi
    rollout "$PREV_RELEASE_DIR" || echo "ERROR: Rollback rollout to '$PREV_RELEASE_DIR' also failed!" >&2
  else
    echo "Rollout failed and no prior verified release exists to roll back to." >&2
  fi
  exit 1
fi

# Atomically switch active release pointer ONLY after rollout + smoke + Tunnel readiness succeed.
# Preserves previous complete release at $PREVIOUS_LINK and performs ONE atomic rename(2) on $CURRENT_LINK.
# Guard: current and previous must NEVER point to failed-rel-* directories.
CANDIDATE_BASE="$(basename "$CANDIDATE_DIR")"
[[ "$CANDIDATE_BASE" == rel-* && "$CANDIDATE_BASE" != failed-rel-* ]] || {
  echo "ERROR: Refusing to point current at non-release directory '$CANDIDATE_DIR'." >&2
  exit 1
}
CANDIDATE_REL="releases/${CANDIDATE_BASE}"
if [[ -n "$PREV_RELEASE_DIR" && "$PREV_RELEASE_DIR" != "$CANDIDATE_DIR" ]]; then
  PREV_BASE="$(basename "$PREV_RELEASE_DIR")"
  [[ "$PREV_BASE" == rel-* && "$PREV_BASE" != failed-rel-* ]] || {
    echo "ERROR: Refusing to point previous at non-release directory '$PREV_RELEASE_DIR'." >&2
    exit 1
  }
  PREV_REL="releases/${PREV_BASE}"
  atomic_symlink "$PREV_REL" "$PREVIOUS_LINK"
fi
atomic_symlink "$CANDIDATE_REL" "$CURRENT_LINK"
PROMOTED=true

# Retain current, previous, and the 3 newest normal rel-* releases; retain at most the 2 newest failed-rel-* dirs.
python3 - "$RELEASES_DIR" "$CURRENT_LINK" "$PREVIOUS_LINK" <<'INNER_PY'
import shutil, sys
from pathlib import Path

releases_dir = Path(sys.argv[1])
keep = set()
for link in sys.argv[2:4]:
    p = Path(link)
    if p.exists():
        resolved = p.resolve()
        if resolved.name.startswith("rel-") and not resolved.name.startswith("failed-rel-"):
            keep.add(resolved)

dirs = sorted(
    [d for d in releases_dir.iterdir() if d.is_dir() and d.name.startswith("rel-")],
    key=lambda d: d.name,
    reverse=True,
)
for d in dirs[:3]:
    keep.add(d.resolve())
for d in dirs[3:]:
    if d.resolve() not in keep:
        shutil.rmtree(d, ignore_errors=True)

failed_dirs = sorted(
    [d for d in releases_dir.iterdir() if d.is_dir() and d.name.startswith("failed-rel-")],
    key=lambda d: d.name,
    reverse=True,
)
for d in failed_dirs[2:]:
    shutil.rmtree(d, ignore_errors=True)
INNER_PY

echo "OK: Promoted verified release '${CANDIDATE_REL}' atomically to '${CURRENT_LINK}'."

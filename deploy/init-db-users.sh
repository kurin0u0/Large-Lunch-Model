#!/usr/bin/env bash
# Initialize and reconcile least-privilege MySQL accounts for staging/production:
#   - DB_MIGRATION_USER (llm_migrator): tightened DDL + DML on escaped DB_NAME pattern only
#   - DB_APP_USER (llm_app): post-migration per-table minimal DML from deploy/db-app-grants.json
#     (excludes flyway_schema_history; security_audit is INSERT-only; catalog_audit/ai_reconciliation
#     are SELECT/INSERT; DELETE only on auth_session, conversation, ai_request)
#   - DB_BACKUP_USER (llm_backup): SELECT/SHOW VIEW/TRIGGER/EVENT + SHOW_ROUTINE for mysqldump
#   - DB_MONITOR_USER (llm_monitor): SELECT on ai_request only for health-monitor.sh
# Privilege reconciliation is ADDITIVE-FIRST (grants missing privileges before revoking excess
# table/schema/global privileges) so active accounts do not suffer a REVOKE-ALL outage window.
# Note: MySQL GRANT/REVOKE statements are non-transactional; if reconciliation fails mid-way,
# this script dumps current SHOW GRANTS for all managed accounts and prints recovery steps.
# All accounts enforce REQUIRE SSL. Never passes passwords in CLI argv or echoes credentials to stdout.
set -euo pipefail
umask 077

PHASE="auto"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --phase) PHASE="$2"; shift 2 ;;
    -h|--help)
      cat <<'EOF'
Usage: deploy/init-db-users.sh [--phase auto|pre-migrate|post-migrate]
  auto          Create/update accounts; reconcile per-table app/monitor grants from deploy/db-app-grants.json if migrated (default)
  pre-migrate   Fresh DB ONLY: create DB, migrator/backup accounts, and zero-grant app/monitor shells before Flyway runs
                (exits 10 and refuses to run if Flyway/business tables already exist so live llm_app privileges are never touched)
  post-migrate  Require Flyway (>= MIN_FLYWAY_VERSION, zero failed migrations, gate seed rows) + all tables in
                deploy/db-app-grants.json to exist, reconcile grants additive-first, and verify boundaries
EOF
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

case "$PHASE" in
  auto|pre-migrate|post-migrate) ;;
  *) echo "Invalid --phase '$PHASE' (use auto, pre-migrate, or post-migrate)" >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
GRANTS_FILE="${DB_APP_GRANTS_FILE:-$SCRIPT_DIR/db-app-grants.json}"
[[ -r "$GRANTS_FILE" ]] || { echo "ERROR: Missing readable grants manifest: $GRANTS_FILE" >&2; exit 2; }

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
MIN_FLYWAY_VERSION="${MIN_FLYWAY_VERSION:-12}"
INIT_REQUIRE_SERVICE_ACCOUNTS="${INIT_REQUIRE_SERVICE_ACCOUNTS:-true}"
DIRECT_MYSQL_HOST="${INIT_DB_DIRECT_MYSQL_HOST:-}"
DIRECT_MYSQL_PORT="${INIT_DB_DIRECT_MYSQL_PORT:-}"
DIRECT_MYSQL_MODE=false
if [[ -n "$DIRECT_MYSQL_HOST" || -n "$DIRECT_MYSQL_PORT" ]]; then
  [[ -n "$DIRECT_MYSQL_HOST" ]] || { echo "ERROR: INIT_DB_DIRECT_MYSQL_HOST must be set when enabling direct MySQL mode." >&2; exit 2; }
  DIRECT_MYSQL_PORT="${DIRECT_MYSQL_PORT:-3306}"
  [[ "$DIRECT_MYSQL_HOST" =~ ^[A-Za-z0-9.:-]+$ ]] || { echo "ERROR: Invalid INIT_DB_DIRECT_MYSQL_HOST: $DIRECT_MYSQL_HOST" >&2; exit 2; }
  [[ "$DIRECT_MYSQL_PORT" =~ ^[0-9]+$ ]] || { echo "ERROR: Invalid INIT_DB_DIRECT_MYSQL_PORT: $DIRECT_MYSQL_PORT" >&2; exit 2; }
  command -v mysql >/dev/null 2>&1 || { echo "ERROR: Host mysql client is required for direct MySQL mode." >&2; exit 2; }
  DIRECT_MYSQL_MODE=true
  echo "NOTICE: Direct MySQL mode enabled (CI/test only; target=${DIRECT_MYSQL_HOST}:${DIRECT_MYSQL_PORT}); bypassing Docker Compose."
else
  COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
  if [[ -z "${LUNCH_COMPOSE_FILE:-}" ]]; then
    if [[ -r "$LUNCH_ROOT/staging/current/compose.staging.yaml" ]]; then
      COMPOSE_FILE="$LUNCH_ROOT/staging/current/compose.staging.yaml"
    else
      COMPOSE_FILE="$LUNCH_ROOT/staging/compose.staging.yaml"
    fi
  else
    COMPOSE_FILE="$LUNCH_COMPOSE_FILE"
  fi
  MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"
fi

[[ "$MIN_FLYWAY_VERSION" =~ ^[0-9]+$ ]] || { echo "Invalid MIN_FLYWAY_VERSION: $MIN_FLYWAY_VERSION" >&2; exit 2; }

read_env_val() {
  local file="$1" key="$2"
  awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { if (!found) exit 1 }' "$file"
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

validate_ident() {
  local name="$1" val="$2"
  [[ "$val" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || {
    echo "Invalid MySQL identifier for $name: $val" >&2
    exit 2
  }
}

sql_escape() {
  printf '%s' "$1" | sed "s/'/''/g"
}

# Escape '_' wildcard for MySQL database-level GRANT patterns (partial_revokes=OFF treats '_' as single-char wildcard).
escape_db_grant_pattern() {
  printf '%s' "$1" | sed 's/_/\\_/g'
}

for f in mysql migration api; do
  env_path="$LUNCH_ENV_DIR/$f.env"
  test -s "$env_path" || { echo "Missing $env_path" >&2; exit 2; }
  check_env_perms "$env_path"
done

DB_NAME="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_DATABASE)"
ROOT_PASS="$(read_env_val "$LUNCH_ENV_DIR/mysql.env" MYSQL_ROOT_PASSWORD)"
MIG_DB="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_NAME)"
MIG_USER="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_MIGRATION_USER)"
MIG_PASS="$(read_env_val "$LUNCH_ENV_DIR/migration.env" DB_MIGRATION_PASSWORD)"
APP_DB="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_NAME)"
APP_USER="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_USER)"
APP_PASS="$(read_env_val "$LUNCH_ENV_DIR/api.env" DB_APP_PASSWORD)"

validate_ident MYSQL_DATABASE "$DB_NAME"
validate_ident DB_MIGRATION_USER "$MIG_USER"
validate_ident DB_APP_USER "$APP_USER"

[[ "$DB_NAME" == "$MIG_DB" && "$DB_NAME" == "$APP_DB" ]] || {
  echo "DB_NAME mismatch across mysql.env, migration.env, and api.env" >&2
  exit 2
}
[[ "$MIG_USER" != "root" && "$APP_USER" != "root" && "$MIG_USER" != "$APP_USER" ]] || {
  echo "Migration and app DB users must be distinct non-root accounts" >&2
  exit 2
}
[[ -n "$ROOT_PASS" && -n "$MIG_PASS" && -n "$APP_PASS" ]] || {
  echo "Database passwords must be non-empty" >&2
  exit 2
}
[[ "$ROOT_PASS" != "$MIG_PASS" && "$ROOT_PASS" != "$APP_PASS" && "$MIG_PASS" != "$APP_PASS" ]] || {
  echo "root, migration, and app DB passwords must all be distinct" >&2
  exit 2
}

BACKUP_USER=""
BACKUP_PASS=""
if [[ -s "$LUNCH_ENV_DIR/backup-db.env" ]]; then
  check_env_perms "$LUNCH_ENV_DIR/backup-db.env"
  BACKUP_DB="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_NAME)"
  BACKUP_USER="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_BACKUP_USER)"
  BACKUP_PASS="$(read_env_val "$LUNCH_ENV_DIR/backup-db.env" DB_BACKUP_PASSWORD)"
  validate_ident DB_BACKUP_USER "$BACKUP_USER"
  [[ "$BACKUP_DB" == "$DB_NAME" ]] || { echo "DB_NAME mismatch in backup-db.env" >&2; exit 2; }
  [[ -n "$BACKUP_PASS" && "$BACKUP_USER" != "root" && "$BACKUP_USER" != "$MIG_USER" && "$BACKUP_USER" != "$APP_USER" ]] || {
    echo "Invalid or duplicate backup DB user/password" >&2; exit 2
  }
  [[ "$BACKUP_PASS" != "$ROOT_PASS" && "$BACKUP_PASS" != "$MIG_PASS" && "$BACKUP_PASS" != "$APP_PASS" ]] || {
    echo "Backup DB password must be distinct from root/migrator/app passwords" >&2; exit 2
  }
elif [[ "$INIT_REQUIRE_SERVICE_ACCOUNTS" == "true" ]]; then
  echo "ERROR: Missing required $LUNCH_ENV_DIR/backup-db.env." >&2
  echo "       For existing hosts upgrading to Phase 2, run deploy/bootstrap-vps.sh --skip-ufw first (preserves existing env files and creates missing backup-db.env/monitor-db.env), then re-run init-db-users.sh." >&2
  exit 2
fi

MON_USER=""
MON_PASS=""
if [[ -s "$LUNCH_ENV_DIR/monitor-db.env" ]]; then
  check_env_perms "$LUNCH_ENV_DIR/monitor-db.env"
  MON_DB="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_NAME)"
  MON_USER="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_MONITOR_USER)"
  MON_PASS="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_MONITOR_PASSWORD)"
  validate_ident DB_MONITOR_USER "$MON_USER"
  [[ "$MON_DB" == "$DB_NAME" ]] || { echo "DB_NAME mismatch in monitor-db.env" >&2; exit 2; }
  [[ -n "$MON_PASS" && "$MON_USER" != "root" && "$MON_USER" != "$MIG_USER" && "$MON_USER" != "$APP_USER" && "$MON_USER" != "$BACKUP_USER" ]] || {
    echo "Invalid or duplicate monitor DB user/password" >&2; exit 2
  }
  [[ "$MON_PASS" != "$ROOT_PASS" && "$MON_PASS" != "$MIG_PASS" && "$MON_PASS" != "$APP_PASS" && "$MON_PASS" != "$BACKUP_PASS" ]] || {
    echo "Monitor DB password must be distinct from other DB passwords" >&2; exit 2
  }
elif [[ "$INIT_REQUIRE_SERVICE_ACCOUNTS" == "true" ]]; then
  echo "ERROR: Missing required $LUNCH_ENV_DIR/monitor-db.env." >&2
  echo "       For existing hosts upgrading to Phase 2, run deploy/bootstrap-vps.sh --skip-ufw first (preserves existing env files and creates missing backup-db.env/monitor-db.env), then re-run init-db-users.sh." >&2
  exit 2
fi

DB_GRANT_PATTERN="$(escape_db_grant_pattern "$DB_NAME")"
MIG_PASS_ESC="$(sql_escape "$MIG_PASS")"
APP_PASS_ESC="$(sql_escape "$APP_PASS")"

if [[ "$DIRECT_MYSQL_MODE" == "false" ]]; then
  export API_IMAGE="${API_IMAGE:-placeholder/api}"
  export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
  export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
  stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")
fi

mysql_root() {
  if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
    MYSQL_PWD="$ROOT_PASS" mysql --protocol=TCP -h "$DIRECT_MYSQL_HOST" -P "$DIRECT_MYSQL_PORT" -uroot --default-character-set=utf8mb4 "$@"
  else
    "${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$@"' _ "$@"
  fi
}

# Ensure target schema exists first, then inspect existing tables & migration readiness BEFORE changing any privileges.
mysql_root -e "CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

EXISTING_TABLES="$(mysql_root -N -B -e "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_TYPE = 'BASE TABLE';")"

FLYWAY_VERSION_SQL="SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE');"
FLYWAY_VER="NONE"
FAILED_MIGRATIONS="0"
GATE_ADMISSION_ROWS="0"
GATE_CLEANUP_ROWS="0"
CATALOG_STATE_ROWS="0"

if grep -qx 'flyway_schema_history' <<< "$EXISTING_TABLES"; then
  FAILED_MIGRATIONS="$(mysql_root -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM flyway_schema_history WHERE success = 0;")"
  FLYWAY_VER="$(mysql_root -N -B "$DB_NAME" -e "$FLYWAY_VERSION_SQL")"
fi
if grep -qx 'admission_gate' <<< "$EXISTING_TABLES"; then
  GATE_ADMISSION_ROWS="$(mysql_root -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM admission_gate WHERE gate_id = 1;")"
fi
if grep -qx 'ai_cleanup_gate' <<< "$EXISTING_TABLES"; then
  GATE_CLEANUP_ROWS="$(mysql_root -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM ai_cleanup_gate WHERE gate_id = 1;")"
fi
if grep -qx 'catalog_state' <<< "$EXISTING_TABLES"; then
  CATALOG_STATE_ROWS="$(mysql_root -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM catalog_state WHERE state_id = 1;")"
fi

# Decide phase safety & migration readiness BEFORE touching any privileges.
# Refuses --phase pre-migrate (exit 10) on an already-initialized schema without revoking anything.
# Refuses --phase post-migrate/auto on failed migrations, low Flyway version, or missing gate seed rows.
APPLY_TABLE_GRANTS="$(
  EXISTING_TABLES="$EXISTING_TABLES" \
  FLYWAY_VER="$FLYWAY_VER" \
  FAILED_MIGRATIONS="$FAILED_MIGRATIONS" \
  GATE_ADMISSION_ROWS="$GATE_ADMISSION_ROWS" \
  GATE_CLEANUP_ROWS="$GATE_CLEANUP_ROWS" \
  CATALOG_STATE_ROWS="$CATALOG_STATE_ROWS" \
  python3 - "$GRANTS_FILE" "$PHASE" "$DB_NAME" "$MIN_FLYWAY_VERSION" <<'INNER_PY'
import json, os, re, sys

grants_file, phase, db_name, min_fw_str = sys.argv[1:5]
min_fw = int(min_fw_str)
existing = {line.strip() for line in os.environ.get("EXISTING_TABLES", "").splitlines() if line.strip()}
flyway_ver = os.environ.get("FLYWAY_VER", "NONE").strip()
failed_migs = int(os.environ.get("FAILED_MIGRATIONS", "0").strip() or "0")
gate_adm = int(os.environ.get("GATE_ADMISSION_ROWS", "0").strip() or "0")
gate_cln = int(os.environ.get("GATE_CLEANUP_ROWS", "0").strip() or "0")
cat_state = int(os.environ.get("CATALOG_STATE_ROWS", "0").strip() or "0")

doc = json.loads(open(grants_file, encoding="utf-8").read())
grants = doc.get("grants")
if not isinstance(grants, dict) or not grants:
    print(f"ERROR: Invalid or empty grants manifest: {grants_file}", file=sys.stderr)
    sys.exit(2)

allowed_privs = {"SELECT", "INSERT", "UPDATE", "DELETE"}
ident_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
for tbl, privs in grants.items():
    if tbl == "flyway_schema_history" or not ident_re.match(tbl):
        print(f"ERROR: Invalid or forbidden table in grants manifest: {tbl}", file=sys.stderr)
        sys.exit(2)
    if not isinstance(privs, list) or not privs or not set(privs).issubset(allowed_privs):
        print(f"ERROR: Invalid privileges for table {tbl}: {privs}", file=sys.stderr)
        sys.exit(2)

has_flyway = "flyway_schema_history" in existing
present_granted = sorted(t for t in grants if t in existing)
missing_granted = sorted(t for t in grants if t not in existing)

def migration_readiness_errors() -> list[str]:
    errs = []
    if not has_flyway:
        errs.append("flyway_schema_history table absent")
    if missing_granted:
        errs.append(f"missing tables={missing_granted}")
    if failed_migs != 0:
        errs.append(f"failed Flyway migrations={failed_migs}")
    if not flyway_ver.isdigit() or int(flyway_ver) < min_fw:
        errs.append(f"Flyway version '{flyway_ver}' < required {min_fw}")
    if gate_adm != 1:
        errs.append(f"admission_gate(gate_id=1) rows={gate_adm} (expected 1)")
    if gate_cln != 1:
        errs.append(f"ai_cleanup_gate(gate_id=1) rows={gate_cln} (expected 1)")
    if cat_state != 1:
        errs.append(f"catalog_state(state_id=1) rows={cat_state} (expected 1)")
    return errs

if phase == "pre-migrate":
    if has_flyway or present_granted:
        print(
            f"ERROR: REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED: Refusing --phase pre-migrate on already-initialized "
            f"database '{db_name}' (flyway_schema_history={'present' if has_flyway else 'absent'}, "
            f"granted_tables={len(present_granted)}/{len(grants)}). "
            f"No privileges were modified. Use --phase post-migrate (or --phase auto) instead.",
            file=sys.stderr,
        )
        sys.exit(10)
    print("false")
elif phase == "post-migrate":
    errs = migration_readiness_errors()
    if errs:
        print(
            f"ERROR: --phase post-migrate refused because schema '{db_name}' is not cleanly migrated: "
            + "; ".join(errs)
            + ". No privileges were modified.",
            file=sys.stderr,
        )
        sys.exit(1)
    print("true")
else:  # auto
    if not has_flyway and not present_granted:
        print("false")
    else:
        errs = migration_readiness_errors()
        if errs:
            print(
                f"ERROR: --phase auto detected a partially or failed-migrated schema '{db_name}': "
                + "; ".join(errs)
                + ". Refusing to modify privileges until migration completes cleanly.",
                file=sys.stderr,
            )
            sys.exit(1)
        print("true")
INNER_PY
)"

# Step 1: Ensure users exist and credentials/REQUIRE SSL are up to date (never revokes privileges).
echo "Ensuring least-privilege MySQL accounts ($MIG_USER, $APP_USER${BACKUP_USER:+, $BACKUP_USER}${MON_USER:+, $MON_USER}) on schema $DB_NAME (grant pattern: $DB_GRANT_PATTERN; phase=$PHASE; table_grants=$APPLY_TABLE_GRANTS)..."
{
  cat <<SQL
CREATE USER IF NOT EXISTS '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
ALTER USER '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
CREATE USER IF NOT EXISTS '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
ALTER USER '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
SQL
  if [[ -n "$BACKUP_USER" ]]; then
    BACKUP_PASS_ESC="$(sql_escape "$BACKUP_PASS")"
    cat <<SQL
CREATE USER IF NOT EXISTS '${BACKUP_USER}'@'%' IDENTIFIED BY '${BACKUP_PASS_ESC}' REQUIRE SSL;
ALTER USER '${BACKUP_USER}'@'%' IDENTIFIED BY '${BACKUP_PASS_ESC}' REQUIRE SSL;
SQL
  fi
  if [[ -n "$MON_USER" ]]; then
    MON_PASS_ESC="$(sql_escape "$MON_PASS")"
    cat <<SQL
CREATE USER IF NOT EXISTS '${MON_USER}'@'%' IDENTIFIED BY '${MON_PASS_ESC}' REQUIRE SSL;
ALTER USER '${MON_USER}'@'%' IDENTIFIED BY '${MON_PASS_ESC}' REQUIRE SSL;
SQL
  fi
} | mysql_root

# Step 2: Inspect current effective privileges of all managed users and compute additive-first diff.
# Missing privileges are GRANTED first; only excess table/schema/global/column privileges are REVOKED afterward.
MANAGED_USERS=("$MIG_USER" "$APP_USER")
[[ -n "$BACKUP_USER" ]] && MANAGED_USERS+=("$BACKUP_USER")
[[ -n "$MON_USER" ]] && MANAGED_USERS+=("$MON_USER")

GRANTEES_IN=""
for u in "${MANAGED_USERS[@]}"; do
  g="'''${u}''@''%'''"
  GRANTEES_IN="${GRANTEES_IN:+${GRANTEES_IN}, }${g}"
done

CUR_USER_PRIVS="$(mysql_root -N -B -r -e "SELECT GRANTEE, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.USER_PRIVILEGES WHERE GRANTEE IN (${GRANTEES_IN});")"
CUR_SCHEMA_PRIVS="$(mysql_root -N -B -r -e "SELECT GRANTEE, TABLE_SCHEMA, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE IN (${GRANTEES_IN});")"
CUR_TABLE_PRIVS="$(mysql_root -N -B -r -e "SELECT GRANTEE, TABLE_SCHEMA, TABLE_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES WHERE GRANTEE IN (${GRANTEES_IN});")"
CUR_COL_PRIVS="$(mysql_root -N -B -r -e "SELECT GRANTEE, TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, PRIVILEGE_TYPE FROM information_schema.COLUMN_PRIVILEGES WHERE GRANTEE IN (${GRANTEES_IN});")"

RECONCILE_SQL="$(
  CUR_USER_PRIVS="$CUR_USER_PRIVS" \
  CUR_SCHEMA_PRIVS="$CUR_SCHEMA_PRIVS" \
  CUR_TABLE_PRIVS="$CUR_TABLE_PRIVS" \
  CUR_COL_PRIVS="$CUR_COL_PRIVS" \
  python3 - "$GRANTS_FILE" "$DB_NAME" "$DB_GRANT_PATTERN" "$APPLY_TABLE_GRANTS" "$MIG_USER" "$APP_USER" "$BACKUP_USER" "$MON_USER" <<'INNER_PY'
import json, os, sys

grants_file, db_name, db_pat, apply_tbl_str, mig_user, app_user, backup_user, mon_user = sys.argv[1:9]
apply_tbl = apply_tbl_str == "true"
doc = json.loads(open(grants_file, encoding="utf-8").read())

def q_ident(name: str) -> str:
    bt = chr(96)
    return bt + name.replace(bt, bt + bt) + bt

def grantee_to_user(grantee: str) -> str:
    # Format in information_schema: 'user'@'%'
    if grantee.startswith("'") and "'@'" in grantee:
        return grantee[1:].split("'@'", 1)[0]
    return grantee

# Desired privilege specs per user: global, schema{pattern: set}, table{(schema, table): set}
desired: dict[str, dict] = {
    mig_user: {
        "global": set(),
        "schema": {
            db_pat: {"ALTER", "CREATE", "DELETE", "DROP", "INDEX", "INSERT", "REFERENCES", "SELECT", "UPDATE"},
        },
        "table": {},
    },
    app_user: {
        "global": set(),
        "schema": {},
        "table": {(db_name, tbl): {p.upper() for p in privs} for tbl, privs in doc["grants"].items()} if apply_tbl else {},
    },
}
if backup_user:
    desired[backup_user] = {
        "global": {"SHOW_ROUTINE"},
        "schema": {
            db_pat: {"SELECT", "SHOW VIEW", "TRIGGER", "EVENT"},
        },
        "table": {},
    }
if mon_user:
    desired[mon_user] = {
        "global": set(),
        "schema": {},
        "table": {(db_name, "ai_request"): {"SELECT"}} if apply_tbl else {},
    }

cur_global: dict[str, set[str]] = {u: set() for u in desired}
cur_global_grantable: dict[str, bool] = {u: False for u in desired}
for line in os.environ.get("CUR_USER_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 3:
        u = grantee_to_user(parts[0].strip())
        if u not in desired:
            continue
        priv = parts[1].strip().upper()
        if priv != "USAGE":
            cur_global[u].add(priv)
        if parts[2].strip().upper() == "YES":
            cur_global_grantable[u] = True

cur_schema: dict[str, dict[str, set[str]]] = {u: {} for u in desired}
cur_schema_grantable: dict[str, set[str]] = {u: set() for u in desired}
for line in os.environ.get("CUR_SCHEMA_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 4:
        u = grantee_to_user(parts[0].strip())
        if u not in desired:
            continue
        sch, priv, gr = parts[1], parts[2].strip().upper(), parts[3].strip().upper()
        cur_schema[u].setdefault(sch, set()).add(priv)
        if gr == "YES":
            cur_schema_grantable[u].add(sch)

cur_table: dict[str, dict[tuple[str, str], set[str]]] = {u: {} for u in desired}
cur_table_grantable: dict[str, set[tuple[str, str]]] = {u: set() for u in desired}
for line in os.environ.get("CUR_TABLE_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 5:
        u = grantee_to_user(parts[0].strip())
        if u not in desired:
            continue
        key = (parts[1], parts[2])
        priv, gr = parts[3].strip().upper(), parts[4].strip().upper()
        cur_table[u].setdefault(key, set()).add(priv)
        if gr == "YES":
            cur_table_grantable[u].add(key)

cur_col: dict[str, dict[tuple[str, str, str], set[str]]] = {u: {} for u in desired}
for line in os.environ.get("CUR_COL_PRIVS", "").splitlines():
    parts = line.split("\t")
    if len(parts) == 5:
        u = grantee_to_user(parts[0].strip())
        if u not in desired:
            continue
        cur_col[u].setdefault((parts[1], parts[2], parts[3]), set()).add(parts[4].strip().upper())

grant_stmts: list[str] = []
revoke_stmts: list[str] = []

for u, spec in desired.items():
    target_user = f"'{u}'@'%'"
    # 1. ADDITIVE GRANTS FIRST (never causes a zero-grant window for active accounts)
    miss_g = sorted(spec["global"] - cur_global[u])
    if miss_g:
        grant_stmts.append(f"GRANT {', '.join(miss_g)} ON *.* TO {target_user};")
    for sch, req_privs in sorted(spec["schema"].items()):
        have = cur_schema[u].get(sch, set())
        miss_s = sorted(req_privs - have)
        if miss_s:
            grant_stmts.append(f"GRANT {', '.join(miss_s)} ON {q_ident(sch)}.* TO {target_user};")
    for (sch, tbl), req_privs in sorted(spec["table"].items()):
        have = cur_table[u].get((sch, tbl), set())
        miss_t = sorted(req_privs - have)
        if miss_t:
            grant_stmts.append(f"GRANT {', '.join(miss_t)} ON {q_ident(sch)}.{q_ident(tbl)} TO {target_user};")

    # 2. TARGETED REVOKES OF EXCESS PRIVILEGES ONLY (column -> table -> schema -> global)
    for (sch, tbl, col), privs in sorted(cur_col[u].items()):
        for p in sorted(privs):
            revoke_stmts.append(f"REVOKE {p} ({q_ident(col)}) ON {q_ident(sch)}.{q_ident(tbl)} FROM {target_user};")

    for (sch, tbl), have in sorted(cur_table[u].items()):
        req = spec["table"].get((sch, tbl), set())
        excess = sorted(have - req)
        if (sch, tbl) in cur_table_grantable[u]:
            excess.append("GRANT OPTION")
        if excess:
            revoke_stmts.append(f"REVOKE {', '.join(excess)} ON {q_ident(sch)}.{q_ident(tbl)} FROM {target_user};")

    for sch, have in sorted(cur_schema[u].items()):
        req = spec["schema"].get(sch, set())
        excess = sorted(have - req)
        if sch in cur_schema_grantable[u]:
            excess.append("GRANT OPTION")
        if excess:
            revoke_stmts.append(f"REVOKE {', '.join(excess)} ON {q_ident(sch)}.* FROM {target_user};")

    excess_g = sorted(cur_global[u] - spec["global"])
    if cur_global_grantable[u]:
        excess_g.append("GRANT OPTION")
    if excess_g:
        revoke_stmts.append(f"REVOKE {', '.join(excess_g)} ON *.* FROM {target_user};")

for stmt in grant_stmts:
    print(stmt)
for stmt in revoke_stmts:
    print(stmt)
if grant_stmts or revoke_stmts:
    print("FLUSH PRIVILEGES;")
INNER_PY
)"

print_actual_grants_and_recovery() {
  echo "ERROR: Privilege reconciliation failed mid-way. MySQL GRANT/REVOKE statements are non-transactional." >&2
  echo "=== Current effective grants on MySQL server ===" >&2
  local u
  for u in "${MANAGED_USERS[@]}"; do
    echo "--- SHOW GRANTS FOR '${u}'@'%' ---" >&2
    mysql_root -N -B -r -e "SHOW GRANTS FOR '${u}'@'%';" >&2 || true
  done
  cat >&2 <<EOF
=== Recovery Steps ===
1. Inspect the failing SQL error and the actual SHOW GRANTS output above.
2. Confirm schema '${DB_NAME}', Flyway history, and deploy/db-app-grants.json are consistent.
3. Re-run: deploy/init-db-users.sh --phase ${PHASE} (reconciliation is idempotent and additive-first).
4. Verify final grants with SHOW GRANTS before resuming application rollout.
EOF
}

if [[ -n "$RECONCILE_SQL" ]]; then
  if ! printf '%s\n' "$RECONCILE_SQL" | mysql_root; then
    print_actual_grants_and_recovery
    exit 1
  fi
fi

if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
  echo "Reconciled per-table minimal privileges for $APP_USER from $GRANTS_FILE additive-first (excluding flyway_schema_history; security_audit INSERT-only)."
else
  echo "Pre-migration phase: $APP_USER created with REQUIRE SSL and 0 table grants."
  echo "Run Flyway migration as $MIG_USER, then run: deploy/init-db-users.sh --phase post-migrate"
fi

# Helper: run mysql check WITHOUT passing password on CLI argv (MYSQL_PWD in direct mode; name-only -e CHECK_PASS in Compose mode)
run_as_user() {
  local user="$1" pass="$2" ssl_mode="$3" db="$4" sql="$5"
  if [[ "$DIRECT_MYSQL_MODE" == "true" ]]; then
    MYSQL_PWD="$pass" mysql --protocol=TCP --ssl-mode="$ssl_mode" -h "$DIRECT_MYSQL_HOST" -P "$DIRECT_MYSQL_PORT" -u "$user" -N -B -r "$db" -e "$sql"
  else
    CHECK_USER="$user" CHECK_PASS="$pass" CHECK_SSL="$ssl_mode" CHECK_DB="$db" CHECK_SQL="$sql" \
      "${stack[@]}" exec -T -e CHECK_USER -e CHECK_PASS -e CHECK_SSL -e CHECK_DB -e CHECK_SQL \
      "$MYSQL_SERVICE" sh -ec '
        MYSQL_PWD="$CHECK_PASS" exec mysql --ssl-mode="$CHECK_SSL" -h 127.0.0.1 -u "$CHECK_USER" -N -B -r "$CHECK_DB" -e "$CHECK_SQL"
      '
  fi
}

expect_denied() {
  local desc="$1" user="$2" pass="$3" db="$4" sql="$5"
  local out rc=0
  out="$(run_as_user "$user" "$pass" REQUIRED "$db" "$sql" 2>&1)" || rc=$?
  if (( rc == 0 )); then
    echo "ERROR: Expected permission denial ($desc), but SQL succeeded!" >&2
    exit 1
  fi
  if ! grep -Eq 'ERROR (1142|1044) ' <<< "$out"; then
    echo "ERROR: Unexpected MySQL error during negative check ($desc): $out" >&2
    exit 1
  fi
}

echo "Verifying TLS enforcement (REQUIRED succeeds, DISABLED rejected) for $MIG_USER..."
run_as_user "$MIG_USER" "$MIG_PASS" REQUIRED "$DB_NAME" "SELECT 1;" | grep -q '^1$'
if run_as_user "$MIG_USER" "$MIG_PASS" DISABLED "$DB_NAME" "SELECT 1;" >/dev/null 2>&1; then
  echo "ERROR: $MIG_USER unexpectedly connected without TLS!" >&2
  exit 1
fi

# Verify escaped wildcard grant pattern prevents cross-schema access when DB_NAME contains '_'.
# Safety guarantee: NEVER touch or drop any pre-existing database.
#   1. Try distinct single-char replacements for the first '_' and pick the first candidate NOT in SCHEMATA.
#   2. If every candidate already exists, abort with error and drop NOTHING.
#   3. Create with plain CREATE DATABASE (no IF NOT EXISTS) and register cleanup ONLY AFTER creation succeeds.
CREATED_PROBE_DB=""
cleanup_probe() {
  if [[ -n "$CREATED_PROBE_DB" ]]; then
    mysql_root -e "DROP DATABASE IF EXISTS \`${CREATED_PROBE_DB}\`;" >/dev/null 2>&1 || true
  fi
}
trap cleanup_probe EXIT

if [[ "$DB_NAME" == *_* ]]; then
  PROBE_DB=""
  for cand in x y z 0 1 2 3 4 5 6 7 8 9 a b c d e f g h j k m n p q r s t u v w; do
    cand_db="${DB_NAME/_/$cand}"
    [[ "$cand_db" == "$DB_NAME" ]] && continue
    exists_cnt="$(mysql_root -N -B -e "SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = '${cand_db}';")"
    if [[ "$exists_cnt" == "0" ]]; then
      PROBE_DB="$cand_db"
      break
    fi
  done
  if [[ -z "$PROBE_DB" ]]; then
    echo "ERROR: All wildcard probe database candidates already exist for '${DB_NAME}'. Refusing to create or drop any existing database." >&2
    exit 1
  fi
  # Plain CREATE DATABASE (without IF NOT EXISTS): fails if a race creates it first; cleanup registered ONLY on success.
  mysql_root -e "CREATE DATABASE \`${PROBE_DB}\`;"
  CREATED_PROBE_DB="$PROBE_DB"
  mysql_root -e "CREATE TABLE \`${CREATED_PROBE_DB}\`.__wildcard_probe (id INT PRIMARY KEY);"

  expect_denied "migrator cross-schema wildcard access" "$MIG_USER" "$MIG_PASS" "$CREATED_PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
  if [[ -n "$BACKUP_USER" ]]; then
    expect_denied "backup cross-schema wildcard access" "$BACKUP_USER" "$BACKUP_PASS" "$CREATED_PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
  fi
fi

if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
  echo "Verifying TLS enforcement and exact least-privilege boundaries for $APP_USER..."
  run_as_user "$APP_USER" "$APP_PASS" REQUIRED "$DB_NAME" "SELECT COUNT(*) FROM catalog_state;" >/dev/null
  if run_as_user "$APP_USER" "$APP_PASS" DISABLED "$DB_NAME" "SELECT 1;" >/dev/null 2>&1; then
    echo "ERROR: $APP_USER unexpectedly connected without TLS!" >&2
    exit 1
  fi

  # Exact set-equality check (zero missing, zero unexpected table/schema/global grants) via app's own connection.
  APP_G_PRIVS="$(run_as_user "$APP_USER" "$APP_PASS" REQUIRED "$DB_NAME" "SELECT PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.USER_PRIVILEGES;")"
  APP_S_PRIVS="$(run_as_user "$APP_USER" "$APP_PASS" REQUIRED "$DB_NAME" "SELECT TABLE_SCHEMA, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES;")"
  APP_T_PRIVS="$(run_as_user "$APP_USER" "$APP_PASS" REQUIRED "$DB_NAME" "SELECT TABLE_SCHEMA, TABLE_NAME, PRIVILEGE_TYPE, IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES;")"
  APP_G_PRIVS="$APP_G_PRIVS" APP_S_PRIVS="$APP_S_PRIVS" APP_T_PRIVS="$APP_T_PRIVS" \
    python3 - "$GRANTS_FILE" "$APP_USER" "$DB_NAME" <<'INNER_PY'
import json, os, sys
grants_file, app_user, db_name = sys.argv[1:4]
expected = {tbl: {p.upper() for p in privs} for tbl, privs in json.loads(open(grants_file, encoding="utf-8").read())["grants"].items()}
errors = []
for ln in os.environ.get("APP_G_PRIVS", "").splitlines():
    parts = ln.split("\t")
    if len(parts) == 2 and (parts[0].strip().upper() != "USAGE" or parts[1].strip().upper() != "NO"):
        errors.append(f"unexpected global privilege: {parts}")
for ln in os.environ.get("APP_S_PRIVS", "").splitlines():
    if ln.strip():
        errors.append(f"unexpected schema privilege: {ln.strip()}")
actual: dict[str, set[str]] = {}
for ln in os.environ.get("APP_T_PRIVS", "").splitlines():
    parts = ln.split("\t")
    if len(parts) == 4:
        sch, tbl, priv, gr = parts[0], parts[1], parts[2].strip().upper(), parts[3].strip().upper()
        if sch != db_name or gr != "NO":
            errors.append(f"unexpected table privilege scope/grantable: {parts}")
        else:
            actual.setdefault(tbl, set()).add(priv)
for tbl in sorted(set(expected) | set(actual)):
    exp = expected.get(tbl, set())
    act = actual.get(tbl, set())
    if exp - act:
        errors.append(f"missing on {tbl}: {sorted(exp - act)}")
    if act - exp:
        errors.append(f"unexpected on {tbl}: {sorted(act - exp)}")
if errors:
    print(f"ERROR: Post-reconciliation grant verification failed for '{app_user}' on '{db_name}':", file=sys.stderr)
    for e in errors:
        print(f"  - {e}", file=sys.stderr)
    sys.exit(1)
INNER_PY

  # Ensure stale probe table cannot mask a real DDL permission check
  mysql_root -e "DROP TABLE IF EXISTS \`${DB_NAME}\`.__priv_check_should_fail;" >/dev/null
  expect_denied "app DDL CREATE TABLE" "$APP_USER" "$APP_PASS" "$DB_NAME" "CREATE TABLE __priv_check_should_fail(id INT);"
  expect_denied "app read flyway_schema_history" "$APP_USER" "$APP_PASS" "$DB_NAME" "SELECT COUNT(*) FROM flyway_schema_history;"
  expect_denied "app SELECT security_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "SELECT COUNT(*) FROM security_audit;"
  expect_denied "app DELETE security_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM security_audit WHERE 1=0;"
  expect_denied "app UPDATE security_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "UPDATE security_audit SET event_type='x' WHERE 1=0;"
  expect_denied "app DELETE catalog_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM catalog_audit WHERE 1=0;"
  expect_denied "app DELETE ai_reconciliation" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM ai_reconciliation WHERE 1=0;"
  if [[ -n "$CREATED_PROBE_DB" ]]; then
    expect_denied "app cross-schema wildcard access" "$APP_USER" "$APP_PASS" "$CREATED_PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
  fi

  if [[ -n "$MON_USER" ]]; then
    echo "Verifying TLS and ai_request-only boundary for $MON_USER..."
    run_as_user "$MON_USER" "$MON_PASS" REQUIRED "$DB_NAME" "SELECT COUNT(*) FROM ai_request;" >/dev/null
    if run_as_user "$MON_USER" "$MON_PASS" DISABLED "$DB_NAME" "SELECT COUNT(*) FROM ai_request;" >/dev/null 2>&1; then
      echo "ERROR: $MON_USER unexpectedly connected without TLS!" >&2
      exit 1
    fi
    expect_denied "monitor read users" "$MON_USER" "$MON_PASS" "$DB_NAME" "SELECT COUNT(*) FROM users;"
  fi
fi

if [[ -n "$BACKUP_USER" ]]; then
  echo "Verifying TLS enforcement for $BACKUP_USER..."
  run_as_user "$BACKUP_USER" "$BACKUP_PASS" REQUIRED "$DB_NAME" "SELECT 1;" | grep -q '^1$'
  if run_as_user "$BACKUP_USER" "$BACKUP_PASS" DISABLED "$DB_NAME" "SELECT 1;" >/dev/null 2>&1; then
    echo "ERROR: $BACKUP_USER unexpectedly connected without TLS!" >&2
    exit 1
  fi
fi

echo "OK: MySQL least-privilege accounts reconciled additive-first and verified (TLS enforced; escaped DB pattern; exact grant equality; boundaries checked; phase=${PHASE}, table_grants=${APPLY_TABLE_GRANTS})."

#!/usr/bin/env bash
# Initialize least-privilege MySQL accounts for staging/production:
#   - DB_MIGRATION_USER (llm_migrator): tightened DDL + DML on escaped DB_NAME pattern only
#   - DB_APP_USER (llm_app): post-migration per-table minimal DML (excludes flyway_schema_history;
#     append-only SELECT/INSERT on audit tables; DELETE only on auth_session, conversation, ai_request)
#   - Optional DB_BACKUP_USER (llm_backup): SELECT/SHOW VIEW/TRIGGER/EVENT + SHOW_ROUTINE for mysqldump
#   - Optional DB_MONITOR_USER (llm_monitor): SELECT on ai_request only for health-monitor.sh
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
  auto          Create/update accounts; apply per-table app/monitor grants from deploy/db-app-grants.json if migrated (default)
  pre-migrate   Fresh DB ONLY: create DB, migrator/backup accounts, and zero-grant app/monitor shells before Flyway runs
                (refuses to run if Flyway/business tables already exist so live llm_app privileges are never revoked)
  post-migrate  Require Flyway + all tables in deploy/db-app-grants.json to exist, apply per-table grants, and verify boundaries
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
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
COMPOSE_FILE="${LUNCH_COMPOSE_FILE:-$LUNCH_ROOT/staging/compose.staging.yaml}"
MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"

read_env_val() {
  local file="$1" key="$2"
  awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { if (!found) exit 1 }' "$file"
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
fi

DB_GRANT_PATTERN="$(escape_db_grant_pattern "$DB_NAME")"
MIG_PASS_ESC="$(sql_escape "$MIG_PASS")"
APP_PASS_ESC="$(sql_escape "$APP_PASS")"

export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")

mysql_root() {
  "${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4 "$@"' _ "$@"
}

# Ensure target schema exists first, then inspect existing tables BEFORE revoking any privileges.
mysql_root -e "CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"

EXISTING_TABLES="$(mysql_root -N -B -e "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = '${DB_NAME}' AND TABLE_TYPE = 'BASE TABLE';")"

# Decide phase safety & generate per-table GRANT SQL from the single-source-of-truth manifest (deploy/db-app-grants.json).
# Refuses --phase pre-migrate on an already-migrated schema BEFORE touching/revoking live llm_app privileges.
PLAN_OUT="$(EXISTING_TABLES="$EXISTING_TABLES" python3 - "$GRANTS_FILE" "$PHASE" "$DB_NAME" "$APP_USER" <<'INNER_PY'
import json, os, re, sys

grants_file, phase, db_name, app_user = sys.argv[1:5]
existing = {line.strip() for line in os.environ.get("EXISTING_TABLES", "").splitlines() if line.strip()}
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

if phase == "pre-migrate":
    if has_flyway or present_granted:
        print(
            f"ERROR: Refusing --phase pre-migrate on already-initialized database '{db_name}' "
            f"(flyway_schema_history={'present' if has_flyway else 'absent'}, "
            f"granted_tables={len(present_granted)}/{len(grants)}). "
            f"No privileges were revoked. Use --phase post-migrate (or --phase auto) instead.",
            file=sys.stderr,
        )
        sys.exit(1)
    apply_grants = False
elif phase == "post-migrate":
    if not has_flyway or missing_granted:
        print(
            f"ERROR: --phase post-migrate requires Flyway migrations to be applied first "
            f"(flyway_schema_history={'present' if has_flyway else 'absent'}, "
            f"missing_tables={missing_granted}). No privileges were revoked.",
            file=sys.stderr,
        )
        sys.exit(1)
    apply_grants = True
else:  # auto
    if has_flyway and not missing_granted:
        apply_grants = True
    elif not has_flyway and not present_granted:
        apply_grants = False
    else:
        print(
            f"ERROR: --phase auto detected a partially migrated schema '{db_name}' "
            f"(flyway_schema_history={'present' if has_flyway else 'absent'}, "
            f"missing_tables={missing_granted}). Refusing to revoke privileges until migration completes.",
            file=sys.stderr,
        )
        sys.exit(1)

print("APPLY_TABLE_GRANTS=" + ("true" if apply_grants else "false"))
if apply_grants:
    for tbl, privs in grants.items():
        priv_csv = ", ".join(privs)
        print(f"GRANT {priv_csv} ON `{db_name}`.`{tbl}` TO '{app_user}'@'%';")
INNER_PY
)"

APPLY_TABLE_GRANTS="$(printf '%s
' "$PLAN_OUT" | head -n 1 | sed 's/^APPLY_TABLE_GRANTS=//')"
APP_GRANT_SQL="$(printf '%s
' "$PLAN_OUT" | tail -n +2)"

# Apply account setup, REVOKE, and (when post-migrate/auto-ready) per-table GRANTs in ONE SQL batch
# so llm_app never experiences a zero-grant window between FLUSH PRIVILEGES calls.
echo "Configuring least-privilege MySQL accounts ($MIG_USER, $APP_USER) on schema $DB_NAME (grant pattern: $DB_GRANT_PATTERN; phase=$PHASE; table_grants=$APPLY_TABLE_GRANTS)..."
{
  cat <<SQL
CREATE USER IF NOT EXISTS '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
ALTER USER '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${MIG_USER}'@'%';
GRANT ALTER, CREATE, DELETE, DROP, INDEX, INSERT, REFERENCES, SELECT, UPDATE
  ON \`${DB_GRANT_PATTERN}\`.* TO '${MIG_USER}'@'%';

CREATE USER IF NOT EXISTS '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
ALTER USER '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${APP_USER}'@'%';
SQL

  if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
    printf '%s
' "$APP_GRANT_SQL"
  fi

  if [[ -n "$BACKUP_USER" ]]; then
    BACKUP_PASS_ESC="$(sql_escape "$BACKUP_PASS")"
    cat <<SQL
CREATE USER IF NOT EXISTS '${BACKUP_USER}'@'%' IDENTIFIED BY '${BACKUP_PASS_ESC}' REQUIRE SSL;
ALTER USER '${BACKUP_USER}'@'%' IDENTIFIED BY '${BACKUP_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${BACKUP_USER}'@'%';
GRANT SELECT, SHOW VIEW, TRIGGER, EVENT ON \`${DB_GRANT_PATTERN}\`.* TO '${BACKUP_USER}'@'%';
GRANT SHOW_ROUTINE ON *.* TO '${BACKUP_USER}'@'%';
SQL
  fi

  if [[ -n "$MON_USER" ]]; then
    MON_PASS_ESC="$(sql_escape "$MON_PASS")"
    cat <<SQL
CREATE USER IF NOT EXISTS '${MON_USER}'@'%' IDENTIFIED BY '${MON_PASS_ESC}' REQUIRE SSL;
ALTER USER '${MON_USER}'@'%' IDENTIFIED BY '${MON_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${MON_USER}'@'%';
SQL
    if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
      echo "GRANT SELECT ON \`${DB_NAME}\`.\`ai_request\` TO '${MON_USER}'@'%';"
    fi
  fi

  echo "FLUSH PRIVILEGES;"
} | mysql_root

if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
  echo "Applied per-table minimal privileges for $APP_USER from $GRANTS_FILE (excluding flyway_schema_history; append-only audits)."
else
  echo "Pre-migration phase: $APP_USER created with REQUIRE SSL and 0 table grants."
  echo "Run Flyway migration as $MIG_USER, then run: deploy/init-db-users.sh --phase post-migrate"
fi

# Helper: run mysql check inside container WITHOUT passing password on CLI argv (name-only -e CHECK_PASS)
run_as_user() {
  local user="$1" pass="$2" ssl_mode="$3" db="$4" sql="$5"
  CHECK_USER="$user" CHECK_PASS="$pass" CHECK_SSL="$ssl_mode" CHECK_DB="$db" CHECK_SQL="$sql" \
    "${stack[@]}" exec -T -e CHECK_USER -e CHECK_PASS -e CHECK_SSL -e CHECK_DB -e CHECK_SQL \
    "$MYSQL_SERVICE" sh -ec '
      MYSQL_PWD="$CHECK_PASS" exec mysql --ssl-mode="$CHECK_SSL" -h 127.0.0.1 -u "$CHECK_USER" -N -B "$CHECK_DB" -e "$CHECK_SQL"
    '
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

# Verify escaped wildcard grant pattern prevents cross-schema access when DB_NAME contains '_'
PROBE_DB=""
cleanup_probe() {
  if [[ -n "$PROBE_DB" ]]; then
    mysql_root -e "DROP DATABASE IF EXISTS \`${PROBE_DB}\`;" >/dev/null 2>&1 || true
  fi
}
trap cleanup_probe EXIT

if [[ "$DB_NAME" == *_* ]]; then
  PROBE_DB="$(printf '%s' "$DB_NAME" | sed 's/_/x/')"
  if [[ "$PROBE_DB" != "$DB_NAME" ]]; then
    mysql_root <<SQL
CREATE DATABASE IF NOT EXISTS \`${PROBE_DB}\`;
CREATE TABLE IF NOT EXISTS \`${PROBE_DB}\`.__wildcard_probe (id INT PRIMARY KEY);
SQL
    expect_denied "migrator cross-schema wildcard access" "$MIG_USER" "$MIG_PASS" "$PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
    if [[ -n "$BACKUP_USER" ]]; then
      expect_denied "backup cross-schema wildcard access" "$BACKUP_USER" "$BACKUP_PASS" "$PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
    fi
  fi
fi

if [[ "$APPLY_TABLE_GRANTS" == "true" ]]; then
  echo "Verifying TLS enforcement and per-table least-privilege boundaries for $APP_USER..."
  run_as_user "$APP_USER" "$APP_PASS" REQUIRED "$DB_NAME" "SELECT COUNT(*) FROM catalog_state;" >/dev/null
  if run_as_user "$APP_USER" "$APP_PASS" DISABLED "$DB_NAME" "SELECT 1;" >/dev/null 2>&1; then
    echo "ERROR: $APP_USER unexpectedly connected without TLS!" >&2
    exit 1
  fi

  # Ensure stale probe table cannot mask a real DDL permission check
  mysql_root -e "DROP TABLE IF EXISTS \`${DB_NAME}\`.__priv_check_should_fail;" >/dev/null
  expect_denied "app DDL CREATE TABLE" "$APP_USER" "$APP_PASS" "$DB_NAME" "CREATE TABLE __priv_check_should_fail(id INT);"
  expect_denied "app read flyway_schema_history" "$APP_USER" "$APP_PASS" "$DB_NAME" "SELECT COUNT(*) FROM flyway_schema_history;"
  expect_denied "app DELETE security_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM security_audit WHERE 1=0;"
  expect_denied "app UPDATE security_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "UPDATE security_audit SET event_type='x' WHERE 1=0;"
  expect_denied "app DELETE catalog_audit" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM catalog_audit WHERE 1=0;"
  expect_denied "app DELETE ai_reconciliation" "$APP_USER" "$APP_PASS" "$DB_NAME" "DELETE FROM ai_reconciliation WHERE 1=0;"
  if [[ -n "$PROBE_DB" ]]; then
    expect_denied "app cross-schema wildcard access" "$APP_USER" "$APP_PASS" "$PROBE_DB" "SELECT 1 FROM __wildcard_probe;"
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

echo "OK: MySQL least-privilege accounts verified (TLS enforced; escaped DB pattern; boundaries checked; phase=${PHASE}, table_grants=${APPLY_TABLE_GRANTS})."

#!/usr/bin/env bash
# Initialize least-privilege MySQL accounts for staging/production:
#   - DB_MIGRATION_USER: DDL + DML on DB_NAME only (Flyway one-shot container)
#   - DB_APP_USER: strict DML only (SELECT, INSERT, UPDATE, DELETE on DB_NAME)
# Both accounts enforce REQUIRE SSL. Never echoes credentials to stdout/logs.
set -euo pipefail
umask 077

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
COMPOSE_FILE="${LUNCH_COMPOSE_FILE:-$LUNCH_ROOT/staging/compose.staging.yaml}"
MYSQL_SERVICE="${MYSQL_SERVICE:-mysql}"

read_env_val() {
  local file="$1" key="$2"
  awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { if (!found) exit 1 }' "$file"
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

for f in mysql migration api; do
  test -s "$LUNCH_ENV_DIR/$f.env" || { echo "Missing $LUNCH_ENV_DIR/$f.env" >&2; exit 2; }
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

MIG_PASS_ESC="$(sql_escape "$MIG_PASS")"
APP_PASS_ESC="$(sql_escape "$APP_PASS")"

export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")

echo "Configuring least-privilege MySQL accounts ($MIG_USER, $APP_USER) on schema $DB_NAME..."
"${stack[@]}" exec -T "$MYSQL_SERVICE" sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot --default-character-set=utf8mb4' <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
ALTER USER '${MIG_USER}'@'%' IDENTIFIED BY '${MIG_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${MIG_USER}'@'%';
GRANT ALTER, CREATE, CREATE TEMPORARY TABLES, DELETE, DROP, INDEX, INSERT, LOCK TABLES, REFERENCES, SELECT, TRIGGER, UPDATE
  ON \`${DB_NAME}\`.* TO '${MIG_USER}'@'%';

CREATE USER IF NOT EXISTS '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
ALTER USER '${APP_USER}'@'%' IDENTIFIED BY '${APP_PASS_ESC}' REQUIRE SSL;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '${APP_USER}'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`${DB_NAME}\`.* TO '${APP_USER}'@'%';

FLUSH PRIVILEGES;
SQL

echo "Verifying TLS connectivity and strict DML boundary for $APP_USER..."
"${stack[@]}" exec -T -e "CHECK_PASS=$APP_PASS" -e "CHECK_USER=$APP_USER" -e "CHECK_DB=$DB_NAME" \
  "$MYSQL_SERVICE" sh -ec '
  MYSQL_PWD="$CHECK_PASS" mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$CHECK_USER" -N -B "$CHECK_DB" -e "SELECT 1;" | grep -q "^1$"
  if MYSQL_PWD="$CHECK_PASS" mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$CHECK_USER" "$CHECK_DB" -e "CREATE TABLE __priv_check_should_fail(id INT);" >/dev/null 2>&1; then
    echo "ERROR: app user unexpectedly allowed DDL!" >&2
    exit 1
  fi
'
echo "OK: MySQL least-privilege accounts verified (TLS required; app user denied DDL)."

#!/usr/bin/env bash
# Lightweight host health, disk (<20% free), verified backup freshness, and reconciliation/lease backlog check
# (spec docs/05-delivery/deployment-requirements.md §7.1). Outputs redacted JSON; never logs secrets.
set -euo pipefail

LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
COMPOSE_FILE="${LUNCH_COMPOSE_FILE:-$LUNCH_ROOT/staging/compose.staging.yaml}"
COMPOSE_EXTRA_FILE="${LUNCH_COMPOSE_EXTRA_FILE:-}"
BACKUP_DIR="${BACKUP_DIR:-$LUNCH_ROOT/backups}"
MAX_DISK_USED_PCT="${MAX_DISK_USED_PCT:-80}"
MAX_BACKUP_AGE_HOURS="${MAX_BACKUP_AGE_HOURS:-26}"
ALERT_WEBHOOK_URL="${ALERT_WEBHOOK_URL:-}"
SKIP_BACKUP_CHECK="${SKIP_BACKUP_CHECK:-false}"
MONITOR_ALLOW_ROOT_FALLBACK="${MONITOR_ALLOW_ROOT_FALLBACK:-false}"

read_env_val() {
  local file="$1" key="$2"
  awk -F= -v k="$key" '$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { if (!found) exit 1 }' "$file"
}

check_env_perms() {
  local path="$1"
  local perms
  perms=$(stat -c '%a' "$path" 2>/dev/null || stat -f '%Lp' "$path")
  [[ "$perms" == "600" || "$perms" == "400" ]]
}

export API_IMAGE="${API_IMAGE:-placeholder/api}"
export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")
if [[ -n "$COMPOSE_EXTRA_FILE" ]]; then
  stack+=(-f "$COMPOSE_EXTRA_FILE")
fi
ALERTS=()

add_alert() {
  ALERTS+=("$1")
}

# 1. Container health check
SERVICES=(mysql redis api ai web)
if [[ -s "$LUNCH_ENV_DIR/tunnel.env" ]]; then
  SERVICES+=(cloudflared)
fi

for svc in "${SERVICES[@]}"; do
  cid="$("${stack[@]}" ps -q "$svc" 2>/dev/null | head -n 1 || true)"
  if [[ -z "$cid" ]]; then
    add_alert "container_missing:${svc}"
    continue
  fi
  status="$(docker inspect --format '{{.State.Status}}' "$cid" 2>/dev/null || echo unknown)"
  health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null || echo unknown)"
  restarts="$(docker inspect --format '{{.RestartCount}}' "$cid" 2>/dev/null || echo 0)"
  if [[ "$status" != "running" ]]; then
    add_alert "container_not_running:${svc}:${status}"
  elif [[ "$health" != "healthy" && "$health" != "none" ]]; then
    add_alert "container_unhealthy:${svc}:${health}"
  fi
  if [[ "$restarts" =~ ^[0-9]+$ ]] && (( restarts >= 3 )); then
    add_alert "container_restarts:${svc}:${restarts}"
  fi
done

# 2. Internal edge HTTP probe via web container
if ! "${stack[@]}" exec -T web wget -qO- http://127.0.0.1:8080/healthz 2>/dev/null | grep -q '^ok$'; then
  add_alert "web_healthz_failed"
fi
if ! "${stack[@]}" exec -T web wget -qO- http://127.0.0.1:8080/api/v1/restaurants 2>/dev/null | grep -q '"code":"OK"'; then
  add_alert "api_restaurants_probe_failed"
fi

# 3. Disk space check (alert if free space < 20%, i.e., used > 80%)
CHECK_PATH="$LUNCH_ROOT"
[[ -d "$CHECK_PATH" ]] || CHECK_PATH="/"
DISK_USED_PCT="$(df -P "$CHECK_PATH" | awk 'NR==2 { gsub(/%/, "", $5); print $5 }')"
if [[ "$DISK_USED_PCT" =~ ^[0-9]+$ ]] && (( DISK_USED_PCT > MAX_DISK_USED_PCT )); then
  add_alert "disk_usage_high:${DISK_USED_PCT}pct"
fi

# 4. Verified encrypted backup freshness & last-run status check
LATEST_BACKUP_AGE_HOURS=-1
if [[ "$SKIP_BACKUP_CHECK" != "true" ]]; then
  status_file="$BACKUP_DIR/latest-status.json"
  success_file="$BACKUP_DIR/latest-success.json"

  if [[ -r "$status_file" ]]; then
    last_status="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("status","unknown"))' "$status_file" 2>/dev/null || echo invalid)"
    if [[ "$last_status" != "ok" ]]; then
      add_alert "backup_last_run_failed:${last_status}"
    fi
  fi

  if [[ ! -r "$success_file" ]]; then
    add_alert "encrypted_backup_success_marker_missing"
  else
    parsed="$(python3 - "$success_file" <<'INNER_PY' 2>/dev/null || echo "INVALID"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
if d.get("status") != "ok" or not d.get("archive") or not isinstance(d.get("epoch"), int):
    print("INVALID")
else:
    print(f"{d['archive']} {d['epoch']}")
INNER_PY
)"
    if [[ "$parsed" == "INVALID" ]]; then
      add_alert "encrypted_backup_marker_invalid"
    else
      read -r latest_name latest_epoch <<< "$parsed"
      latest_path="$BACKUP_DIR/$latest_name"
      if [[ ! -s "$latest_path" || ! -s "${latest_path}.sha256" ]]; then
        add_alert "encrypted_backup_artifact_missing"
      else
        if command -v sha256sum >/dev/null 2>&1; then
          sha_ok="$( (cd "$BACKUP_DIR" && sha256sum -c "${latest_name}.sha256" >/dev/null 2>&1) && echo ok || echo fail )"
        else
          sha_ok="$( (cd "$BACKUP_DIR" && shasum -a 256 -c "${latest_name}.sha256" >/dev/null 2>&1) && echo ok || echo fail )"
        fi
        if [[ "$sha_ok" != "ok" ]]; then
          add_alert "encrypted_backup_checksum_failed"
        fi
        now="$(date +%s)"
        LATEST_BACKUP_AGE_HOURS=$(( (now - latest_epoch) / 3600 ))
        if (( LATEST_BACKUP_AGE_HOURS > MAX_BACKUP_AGE_HOURS )); then
          add_alert "encrypted_backup_stale:${LATEST_BACKUP_AGE_HOURS}h"
        fi
      fi
    fi
  fi
fi

# 5. MySQL AI reconciliation & stale lease backlog (aligned with AdmissionLedger.java:388-395)
PENDING_RECON="-1"
STALE_PENDING="-1"
STALE_ACTIVE="-1"
STALE_LEASES="-1"

BACKLOG_SQL="SELECT
  (SELECT COUNT(*) FROM ai_request WHERE reconcile = TRUE),
  (SELECT COUNT(*) FROM ai_request WHERE state = 'PENDING' AND deadline <= UTC_TIMESTAMP(6)),
  (SELECT COUNT(*) FROM ai_request WHERE state IN ('ADMITTED','RUNNING') AND deadline <= UTC_TIMESTAMP(6));"

counts=""
query_ok=false
if [[ -s "$LUNCH_ENV_DIR/monitor-db.env" ]] && check_env_perms "$LUNCH_ENV_DIR/monitor-db.env"; then
  MON_DB="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_NAME 2>/dev/null || true)"
  MON_USER="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_MONITOR_USER 2>/dev/null || true)"
  MON_PASS="$(read_env_val "$LUNCH_ENV_DIR/monitor-db.env" DB_MONITOR_PASSWORD 2>/dev/null || true)"
  if [[ -n "$MON_DB" && -n "$MON_USER" && -n "$MON_PASS" ]]; then
    if counts="$(MON_DB="$MON_DB" MON_USER="$MON_USER" MON_PASS="$MON_PASS" \
      "${stack[@]}" exec -T -e MON_DB -e MON_USER -e MON_PASS mysql sh -ec \
      'MYSQL_PWD="$MON_PASS" exec mysql --ssl-mode=REQUIRED -h 127.0.0.1 -u "$MON_USER" -N -B "$MON_DB"' 2>/dev/null <<< "$BACKLOG_SQL")"; then
      query_ok=true
    fi
  fi
elif [[ "$MONITOR_ALLOW_ROOT_FALLBACK" == "true" ]]; then
  if counts="$("${stack[@]}" exec -T mysql sh -ec \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE"' 2>/dev/null <<< "$BACKLOG_SQL")"; then
    query_ok=true
  fi
else
  add_alert "monitor_db_env_missing"
fi

if [[ "$query_ok" == "true" ]]; then
  read -r PENDING_RECON STALE_PENDING STALE_ACTIVE <<< "$counts"
  if [[ "$PENDING_RECON" =~ ^[0-9]+$ && "$STALE_PENDING" =~ ^[0-9]+$ && "$STALE_ACTIVE" =~ ^[0-9]+$ ]]; then
    STALE_LEASES=$(( STALE_PENDING + STALE_ACTIVE ))
    if (( PENDING_RECON > 0 )); then
      add_alert "reconciliation_backlog:${PENDING_RECON}"
    fi
    if (( STALE_PENDING > 0 )); then
      add_alert "stale_pending_ai_leases:${STALE_PENDING}"
    fi
    if (( STALE_ACTIVE > 0 )); then
      add_alert "stale_active_ai_leases:${STALE_ACTIVE}"
    fi
  else
    add_alert "mysql_backlog_parse_failed"
  fi
elif [[ ! " ${ALERTS[*]} " =~ " monitor_db_env_missing " ]]; then
  add_alert "mysql_backlog_query_failed"
fi

ALERT_COUNT="${#ALERTS[@]}"
STATUS="OK"
if (( ALERT_COUNT > 0 )); then
  STATUS="ALERT"
fi

ALERTS_JSON="[]"
if (( ALERT_COUNT > 0 )); then
  ALERTS_JSON="$(printf '%s\n' "${ALERTS[@]}" | python3 -c 'import json,sys; print(json.dumps([l.strip() for l in sys.stdin if l.strip()]))')"
fi

REPORT=$(cat <<EOF
{"ts":"$(date -u +%Y-%m-%dT%H:%M:%SZ)","status":"${STATUS}","disk_used_pct":${DISK_USED_PCT},"latest_backup_age_hours":${LATEST_BACKUP_AGE_HOURS},"pending_reconciliation":${PENDING_RECON},"stale_pending_leases":${STALE_PENDING},"stale_active_leases":${STALE_ACTIVE},"stale_ai_leases":${STALE_LEASES},"alerts":${ALERTS_JSON}}
EOF
)
echo "$REPORT"

if (( ALERT_COUNT > 0 )); then
  if [[ -n "$ALERT_WEBHOOK_URL" ]]; then
    curl -fsS -m 10 -H "Content-Type: application/json" \
      -d "{\"text\":\"Large-Lunch staging alert: ${ALERTS[*]}\"}" \
      "$ALERT_WEBHOOK_URL" >/dev/null 2>&1 || true
  fi
  exit 1
fi

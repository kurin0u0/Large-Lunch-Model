#!/usr/bin/env bash
# Lightweight VPS health, disk (<20% free), backup freshness, and reconciliation backlog check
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

# 4. Encrypted backup freshness check
LATEST_BACKUP_AGE_HOURS=-1
if [[ "$SKIP_BACKUP_CHECK" != "true" ]]; then
  latest="$(find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'mysql-*.sql.gz.cms' -o -name 'mysql-*.sql.gz.age' \) -print 2>/dev/null | sort | tail -n 1 || true)"
  if [[ -z "$latest" ]]; then
    add_alert "encrypted_backup_missing"
  else
    mtime="$(stat -c '%Y' "$latest" 2>/dev/null || stat -f '%m' "$latest")"
    now="$(date +%s)"
    LATEST_BACKUP_AGE_HOURS=$(( (now - mtime) / 3600 ))
    if (( LATEST_BACKUP_AGE_HOURS > MAX_BACKUP_AGE_HOURS )); then
      add_alert "encrypted_backup_stale:${LATEST_BACKUP_AGE_HOURS}h"
    fi
  fi
fi

# 5. MySQL AI reconciliation & stale lease backlog
PENDING_RECON="-1"
STALE_LEASES="-1"
if counts="$("${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h 127.0.0.1 -uroot -N -B "$MYSQL_DATABASE"' 2>/dev/null <<'SQL'
SELECT
  (SELECT COUNT(*) FROM ai_request WHERE reconcile = TRUE),
  (SELECT COUNT(*) FROM ai_request WHERE state IN ('ADMITTED','RUNNING') AND deadline < UTC_TIMESTAMP());
SQL
)"; then
  PENDING_RECON="$(awk '{print $1}' <<< "$counts")"
  STALE_LEASES="$(awk '{print $2}' <<< "$counts")"
  if [[ "$PENDING_RECON" =~ ^[0-9]+$ ]] && (( PENDING_RECON > 0 )); then
    add_alert "reconciliation_backlog:${PENDING_RECON}"
  fi
  if [[ "$STALE_LEASES" =~ ^[0-9]+$ ]] && (( STALE_LEASES > 0 )); then
    add_alert "stale_ai_leases:${STALE_LEASES}"
  fi
else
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
{"ts":"$(date -u +%Y-%m-%dT%H:%M:%SZ)","status":"${STATUS}","disk_used_pct":${DISK_USED_PCT},"latest_backup_age_hours":${LATEST_BACKUP_AGE_HOURS},"pending_reconciliation":${PENDING_RECON},"stale_ai_leases":${STALE_LEASES},"alerts":${ALERTS_JSON}}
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

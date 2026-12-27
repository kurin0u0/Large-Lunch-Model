#!/usr/bin/env bash
# Lightweight host health, disk (<20% free), verified scheduled backup freshness (including R2 upload check
# when configured and filename-bound SHA-256 verification), deploy state marker checks
# (.promotion-recovery-needed, .last-unrecovered-failed, .deploy-in-progress), and reconciliation/lease backlog check
# (spec docs/05-delivery/deployment-requirements.md §7.1). Outputs redacted JSON; never logs secrets.

add_alert() {
  ALERTS+=("$1")
}

# Sourceable 2b check for deploy state markers (astra-R4-P1-2, P2-1, astra-R5-P1-3).
# Caller provides `ALERTS=()` (or defines `add_alert`). Never exits early.
check_deploy_state_markers() {
  local staging_dir="$1"
  local max_in_progress_min="${2:-${MAX_DEPLOY_IN_PROGRESS_MINUTES:-30}}"

  if [[ -e "${staging_dir}/.promotion-recovery-needed" ]]; then
    add_alert "promotion_recovery_needed"
  fi

  if [[ -e "${staging_dir}/.last-unrecovered-failed" ]]; then
    local unrec_name=""
    unrec_name="$(head -n 1 "${staging_dir}/.last-unrecovered-failed" 2>/dev/null | tr -d '\r\n' || true)"
    if [[ "$unrec_name" =~ ^rel-[A-Za-z0-9._-]+$ ]]; then
      add_alert "unrecovered_failed_release:${unrec_name}"
    else
      add_alert "unrecovered_failed_release:unknown"
    fi
  fi

  if [[ -e "${staging_dir}/.deploy-in-progress" ]]; then
    local dep_age_min
    dep_age_min="$(python3 - "${staging_dir}/.deploy-in-progress" <<'INNER_PY' 2>/dev/null || echo "-1"
import json, os, sys, time
p = sys.argv[1]
doc = json.loads(open(p, encoding="utf-8").read())
if not isinstance(doc, dict):
    sys.exit(1)
cand = doc.get("candidate")
if not isinstance(cand, str) or not cand.startswith("rel-") or "/" in cand or ".." in cand:
    sys.exit(1)
started_raw = doc.get("started_epoch")
if isinstance(started_raw, (int, float)) and not isinstance(started_raw, bool):
    started = float(started_raw)
else:
    started = os.path.getmtime(p)
print(int(max(0, (time.time() - started) // 60)))
INNER_PY
)"
    if [[ "$dep_age_min" =~ ^[0-9]+$ ]] && (( dep_age_min >= max_in_progress_min )); then
      add_alert "deploy_in_progress_stale:${dep_age_min}m"
    elif [[ ! "$dep_age_min" =~ ^[0-9]+$ ]]; then
      add_alert "deploy_in_progress_marker_unreadable"
    fi
  fi
}

read_env_val() {
  local file="$1" key="$2"
  python3 "$ENV_FILE_TOOL" get "$file" "$key"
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
  [[ "$perms" == "600" || "$perms" == "400" ]] || return 1
  owner_uid="$(stat_uid "$path")"
  euid="$(id -u)"
  if [[ "$euid" != "0" ]]; then
    [[ "$owner_uid" == "$euid" ]] || return 1
  else
    dir_path="$(dirname "$path")"
    dir_uid="$(stat_uid "$dir_path")"
    dir_perms="$(stat_mode "$dir_path")"
    if [[ "$owner_uid" != "0" ]]; then
      [[ "$owner_uid" == "$dir_uid" && ( "$dir_perms" == "700" || "$dir_perms" == "750" ) ]] || return 1
    fi
  fi
  return 0
}

main() {
  set -euo pipefail

  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
  ENV_FILE_TOOL="${ENV_FILE_TOOL:-$REPO_ROOT/scripts/ops/env_file.py}"
  BACKUP_CONFIG_SH="$REPO_ROOT/scripts/ops/backup_config.sh"
  RELEASE_MANAGER="$REPO_ROOT/deploy/release_manager.py"
  [[ -r "$RELEASE_MANAGER" ]] || { echo "ERROR: Missing readable release manager: $RELEASE_MANAGER" >&2; exit 2; }
  [[ -r "$BACKUP_CONFIG_SH" ]] || { echo "ERROR: Missing readable backup config helper: $BACKUP_CONFIG_SH" >&2; exit 2; }
  # shellcheck source=scripts/ops/backup_config.sh
  source "$BACKUP_CONFIG_SH"

  LUNCH_ROOT="${LUNCH_ROOT:-/opt/large-lunch}"
  LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$LUNCH_ROOT/env}"
  COMPOSE_PROJECT="${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}"
  COMPOSE_EXTRA_FILE="${LUNCH_COMPOSE_EXTRA_FILE:-}"
  MAX_DISK_USED_PCT="${MAX_DISK_USED_PCT:-80}"
  MAX_BACKUP_AGE_HOURS="${MAX_BACKUP_AGE_HOURS:-26}"
  MAX_DEPLOY_IN_PROGRESS_MINUTES="${MAX_DEPLOY_IN_PROGRESS_MINUTES:-30}"
  ALERT_WEBHOOK_URL="${ALERT_WEBHOOK_URL:-}"
  SKIP_BACKUP_CHECK="${SKIP_BACKUP_CHECK:-false}"
  REQUIRE_R2_UPLOAD="${REQUIRE_R2_UPLOAD:-}"
  MONITOR_ALLOW_ROOT_FALLBACK="${MONITOR_ALLOW_ROOT_FALLBACK:-false}"

  ALERTS=()

  # Resolve compose file without exiting on invalid current symlink (astra-R5-P2-10).
  COMPOSE_VALID=false
  COMPOSE_FILE=""
  if [[ -z "${LUNCH_COMPOSE_FILE:-}" ]]; then
    if COMPOSE_FILE="$(python3 "$RELEASE_MANAGER" resolve-compose --staging-dir "$LUNCH_ROOT/staging" 2>/dev/null)" && [[ -n "$COMPOSE_FILE" ]]; then
      COMPOSE_VALID=true
    else
      add_alert "release_pointer_invalid"
    fi
  else
    COMPOSE_FILE="$LUNCH_COMPOSE_FILE"
    COMPOSE_VALID=true
  fi

  export API_IMAGE="${API_IMAGE:-placeholder/api}"
  export AI_IMAGE="${AI_IMAGE:-placeholder/ai}"
  export WEB_IMAGE="${WEB_IMAGE:-placeholder/web}"
  stack=()
  if [[ "$COMPOSE_VALID" == "true" ]]; then
    stack=(docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE")
    if [[ -n "$COMPOSE_EXTRA_FILE" ]]; then
      stack+=(-f "$COMPOSE_EXTRA_FILE")
    fi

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
  fi

  # 2b. Stale deploy-in-progress, unrecovered failed release, or incomplete promotion recovery check
  check_deploy_state_markers "$LUNCH_ROOT/staging" "$MAX_DEPLOY_IN_PROGRESS_MINUTES"

  # 3. Disk space check (alert if free space < 20%, i.e., used > 80%)
  CHECK_PATH="$LUNCH_ROOT"
  [[ -d "$CHECK_PATH" ]] || CHECK_PATH="/"
  DISK_USED_PCT="$(df -P "$CHECK_PATH" | awk 'NR==2 { gsub(/%/, "", $5); print $5 }')"
  if [[ "$DISK_USED_PCT" =~ ^[0-9]+$ ]] && (( DISK_USED_PCT > MAX_DISK_USED_PCT )); then
    add_alert "disk_usage_high:${DISK_USED_PCT}pct"
  fi

  # 4. Verified scheduled encrypted backup freshness, last-run status, filename-bound SHA-256, and R2 upload status
  LATEST_BACKUP_AGE_HOURS=-1
  if [[ "$SKIP_BACKUP_CHECK" != "true" ]]; then
    # Load BACKUP_DIR and R2_REMOTE with identical precedence (process env > backup.env > defaults) and absolute-path check (astra-R4-P2-7, P2-8).
    # Failure records backup_config_invalid without aborting remaining checks or alert delivery (astra-R5-P2-10).
    if ! resolve_backup_config "$ENV_FILE_TOOL" "$LUNCH_ROOT" "$LUNCH_ENV_DIR" 2>/dev/null; then
      add_alert "backup_config_invalid"
    else
      r2_required=false
      if [[ "$REQUIRE_R2_UPLOAD" == "true" ]]; then
        r2_required=true
      elif [[ -z "$REQUIRE_R2_UPLOAD" && -n "${R2_REMOTE:-}" ]]; then
        r2_required=true
      fi

      # Prefer dedicated scheduled backup markers (pre-deploy backups never overwrite these).
      status_file="$BACKUP_DIR/latest-scheduled-status.json"
      [[ -r "$status_file" ]] || status_file="$BACKUP_DIR/latest-status.json"
      success_file="$BACKUP_DIR/latest-scheduled-success.json"
      [[ -r "$success_file" ]] || success_file="$BACKUP_DIR/latest-success.json"

      if [[ -r "$status_file" ]]; then
        status_info="$(python3 - "$status_file" <<'INNER_PY' 2>/dev/null || echo "invalid false"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
st = str(d.get("status", "unknown"))
r2_up = "true" if d.get("r2_uploaded") is True else "false"
print(f"{st} {r2_up}")
INNER_PY
)"
        read -r last_status last_r2_up <<< "$status_info"
        if [[ "$last_status" != "ok" ]]; then
          add_alert "backup_last_run_failed:${last_status}"
        elif [[ "$r2_required" == "true" && "$last_r2_up" != "true" ]]; then
          add_alert "encrypted_backup_r2_not_uploaded"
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
    r2_up = "true" if d.get("r2_uploaded") is True else "false"
    print(f"{d['archive']} {d['epoch']} {r2_up}")
INNER_PY
)"
        if [[ "$parsed" == "INVALID" ]]; then
          add_alert "encrypted_backup_marker_invalid"
        else
          read -r latest_name latest_epoch succ_r2_up <<< "$parsed"
          if [[ "$r2_required" == "true" && "$succ_r2_up" != "true" ]]; then
            if [[ ! " ${ALERTS[*]:-} " =~ " encrypted_backup_r2_not_uploaded " ]]; then
              add_alert "encrypted_backup_r2_not_uploaded"
            fi
          fi
          latest_path="$BACKUP_DIR/$latest_name"
          if [[ ! -s "$latest_path" || ! -s "${latest_path}.sha256" || ! -s "${latest_path}.meta.json" ]]; then
            add_alert "encrypted_backup_artifact_missing"
          else
            bk_rc=0
            python3 - "$latest_path" "${latest_path}.sha256" "${latest_path}.meta.json" <<'INNER_PY' >/dev/null 2>&1 || bk_rc=$?
import hashlib, json, os, re, sys
archive_path, sha_path, meta_path = sys.argv[1:4]
expected_name = os.path.basename(archive_path)
lines = [ln for ln in open(sha_path, encoding="utf-8").read().splitlines() if ln.strip()]
if len(lines) != 1:
    sys.exit(1)
m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", lines[0])
if not m or m.group(2) != expected_name:
    sys.exit(1)
h = hashlib.sha256()
with open(archive_path, "rb") as fh:
    for chunk in iter(lambda: fh.read(1048576), b""):
        h.update(chunk)
actual_sha = h.hexdigest().lower()
if actual_sha != m.group(1).lower():
    sys.exit(1)
meta = json.loads(open(meta_path, encoding="utf-8").read())
if meta.get("archive") != expected_name or str(meta.get("sha256", "")).lower() != actual_sha:
    sys.exit(1)
if meta.get("empty_db_mode") is True:
    sys.exit(2)
INNER_PY
            if (( bk_rc == 2 )); then
              add_alert "encrypted_backup_empty_db_mode"
            elif (( bk_rc != 0 )); then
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
  fi

  # 5. MySQL AI reconciliation & stale lease backlog (aligned with AdmissionLedger.java:388-395)
  PENDING_RECON="-1"
  STALE_PENDING="-1"
  STALE_ACTIVE="-1"
  STALE_LEASES="-1"

  if [[ "$COMPOSE_VALID" == "true" ]]; then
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
    elif [[ ! " ${ALERTS[*]:-} " =~ " monitor_db_env_missing " ]]; then
      add_alert "mysql_backlog_query_failed"
    fi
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
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi

#!/usr/bin/env bash
# Shared backup.env configuration loader and validator for backup-mysql.sh, health-monitor.sh, and staging.sh
# (astra-R3-P1-2, astra-R4-P2-7, astra-R4-P2-8).
# Precedence: process environment > backup.env > defaults.
# Requires BACKUP_DIR to be an absolute path without '..' traversal components.

BACKUP_ENV_ALLOWLIST="BACKUP_CRYPTO,BACKUP_PUBLIC_KEY,BACKUP_DIR,LOCAL_RETENTION_DAYS,R2_REMOTE,R2_RETENTION_DAYS"

_bc_stat_mode() {
  stat -c '%a' "$1" 2>/dev/null || stat -f '%Lp' "$1"
}

_bc_stat_uid() {
  stat -c '%u' "$1" 2>/dev/null || stat -f '%u' "$1"
}

_bc_check_env_perms() {
  local path="$1"
  local perms owner_uid euid dir_path dir_uid dir_perms
  perms="$(_bc_stat_mode "$path")"
  if [[ "$perms" != "600" && "$perms" != "400" ]]; then
    echo "Refusing overly permissive env file ($perms): $path" >&2
    return 3
  fi
  owner_uid="$(_bc_stat_uid "$path")"
  euid="$(id -u)"
  if [[ "$euid" != "0" ]]; then
    if [[ "$owner_uid" != "$euid" ]]; then
      echo "Refusing env file owned by unexpected UID $owner_uid (expected $euid): $path" >&2
      return 3
    fi
  else
    dir_path="$(dirname "$path")"
    dir_uid="$(_bc_stat_uid "$dir_path")"
    dir_perms="$(_bc_stat_mode "$dir_path")"
    if [[ "$owner_uid" != "0" ]]; then
      if [[ "$owner_uid" != "$dir_uid" || ( "$dir_perms" != "700" && "$dir_perms" != "750" ) ]]; then
        echo "Refusing env file owned by UID $owner_uid in dir (uid=$dir_uid mode=$dir_perms): $path" >&2
        return 3
      fi
    fi
  fi
  return 0
}

validate_abs_backup_dir() {
  local dir_val="$1"
  if [[ -z "$dir_val" || "$dir_val" != /* ]]; then
    echo "ERROR: BACKUP_DIR must be an absolute path (got: '${dir_val}')." >&2
    return 2
  fi
  case "/${dir_val}/" in
    */../*)
      echo "ERROR: BACKUP_DIR must not contain '..' path traversal components (got: '${dir_val}')." >&2
      return 2
      ;;
  esac
  return 0
}

resolve_backup_config() {
  local env_file_tool="$1"
  local lunch_root="$2"
  local lunch_env_dir="$3"
  local backup_env_path="${lunch_env_dir}/backup.env"

  if [[ -z "${BACKUP_SKIP_ENV_FILE:-}" && -e "$backup_env_path" ]]; then
    _bc_check_env_perms "$backup_env_path" || return $?
    local dump line key val
    dump="$(python3 "$env_file_tool" dump-allowlist --allow-keys "$BACKUP_ENV_ALLOWLIST" "$backup_env_path")" || return $?
    while IFS= read -r line || [[ -n "$line" ]]; do
      [[ -z "$line" ]] && continue
      key="${line%%=*}"
      val="${line#*=}"
      if [[ -z "${!key:-}" ]]; then
        export "${key}=${val}"
      fi
    done <<< "$dump"
  fi

  BACKUP_DIR="${BACKUP_DIR:-${lunch_root}/backups}"
  BACKUP_CRYPTO="${BACKUP_CRYPTO:-openssl-cms}"
  BACKUP_PUBLIC_KEY="${BACKUP_PUBLIC_KEY:-}"
  LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-3}"
  R2_REMOTE="${R2_REMOTE:-}"
  R2_RETENTION_DAYS="${R2_RETENTION_DAYS:-7}"
  export BACKUP_DIR BACKUP_CRYPTO BACKUP_PUBLIC_KEY LOCAL_RETENTION_DAYS R2_REMOTE R2_RETENTION_DAYS

  validate_abs_backup_dir "$BACKUP_DIR" || return $?
  return 0
}

#!/usr/bin/env bash
# Sourceable runtime helpers for deploy/staging.sh (astra-R4-P1-2, astra-R4-P1-3).
# Contains zero top-level side effects so unit tests can source this file directly without Docker.

# Reject any test-only environment variables before any Docker or backup action runs (astra-R4-P1-3).
reject_staging_test_env_vars() {
  local var val
  while IFS= read -r var; do
    case "$var" in
      BACKUP_TEST_*|BACKUP_DIRECT_MYSQL_*|RESTORE_DRILL_DIRECT_MYSQL_*|INIT_DB_DIRECT_MYSQL_*|INIT_DB_TEST_*)
        val="${!var:-}"
        if [[ -n "$val" ]]; then
          echo "ERROR: Refusing staging deployment with test-only environment variable '${var}' set." >&2
          return 2
        fi
        ;;
    esac
  done < <(compgen -e)
  return 0
}

# Signal and EXIT trap lifecycle for rollout rollback (astra-R4-P1-2).
# Caller defines:
#   - do_rollback()                 (returns 0 on rollback success, non-0 on failure)
#   - handle_failed_candidate_hook() (args: <rollout_started> <rollback_succeeded>)
#   - clear_deploy_in_progress()    (optional; removes persistent .deploy-in-progress marker)
# Caller initializes:
#   PROMOTED=false
#   ROLLOUT_STARTED=false
#   ROLLBACK_ATTEMPTED=false
#   ROLLBACK_SUCCEEDED=false
#   DEPLOY_LOG_FILE=<path>
#   CANDIDATE_DIR=<path>

CAUGHT_SIGNAL=0
IN_EXIT_TRAP=false
ROLLBACK_IN_PROGRESS=false

attempt_rollback_once() {
  if [[ "${ROLLBACK_ATTEMPTED:-false}" == "true" ]]; then
    return 0
  fi
  ROLLBACK_ATTEMPTED=true
  ROLLBACK_IN_PROGRESS=true
  if do_rollback; then
    ROLLBACK_SUCCEEDED=true
    ROLLBACK_IN_PROGRESS=false
    return 0
  else
    ROLLBACK_SUCCEEDED=false
    ROLLBACK_IN_PROGRESS=false
    return 1
  fi
}

on_deploy_signal() {
  local sig="$1"
  if [[ "${IN_EXIT_TRAP:-false}" == "true" || "${ROLLBACK_IN_PROGRESS:-false}" == "true" ]]; then
    # Ignore duplicate signals while rollback/cleanup is already running.
    if (( CAUGHT_SIGNAL == 0 )); then
      CAUGHT_SIGNAL="$sig"
    fi
    return 0
  fi
  CAUGHT_SIGNAL="$sig"
  exit $(( 128 + sig ))
}

on_deploy_exit() {
  local orig_rc=$?
  if [[ "${IN_EXIT_TRAP:-false}" == "true" ]]; then
    return 0
  fi
  IN_EXIT_TRAP=true
  trap '' INT TERM HUP PIPE

  local final_rc="$orig_rc"
  if (( CAUGHT_SIGNAL > 0 )); then
    final_rc=$(( 128 + CAUGHT_SIGNAL ))
  fi

  if [[ "${PROMOTED:-false}" != "true" ]]; then
    if [[ "${ROLLOUT_STARTED:-false}" == "true" && "${ROLLBACK_ATTEMPTED:-false}" != "true" ]]; then
      # FIRST step before ANY output: redirect stdout/stderr to host deploy log so a severed
      # SSH session (SIGPIPE) cannot interrupt rollback.
      if [[ -n "${DEPLOY_LOG_FILE:-}" ]]; then
        mkdir -p "$(dirname "$DEPLOY_LOG_FILE")" 2>/dev/null || true
        exec >>"$DEPLOY_LOG_FILE" 2>&1
      fi
      attempt_rollback_once || true
    fi

    if [[ -n "${CANDIDATE_DIR:-}" && -d "$CANDIDATE_DIR" ]]; then
      handle_failed_candidate_hook "${ROLLOUT_STARTED:-false}" "${ROLLBACK_SUCCEEDED:-false}" || true
    fi

    if [[ "${ROLLBACK_SUCCEEDED:-false}" == "true" || "${ROLLOUT_STARTED:-false}" != "true" ]]; then
      if declare -F clear_deploy_in_progress >/dev/null 2>&1; then
        clear_deploy_in_progress || true
      fi
    fi
  fi

  exit "$final_rc"
}

init_deploy_traps() {
  CAUGHT_SIGNAL=0
  IN_EXIT_TRAP=false
  ROLLBACK_IN_PROGRESS=false
  trap 'on_deploy_signal 2' INT
  trap 'on_deploy_signal 15' TERM
  trap 'on_deploy_signal 1' HUP
  trap 'on_deploy_signal 13' PIPE
  trap 'on_deploy_exit' EXIT
}

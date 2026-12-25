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
#   - run_reconcile_promotion()     (optional; prints "promoted" or "not_promoted", non-0 on failure)
# Caller initializes:
#   PROMOTED=false
#   PROMOTION_STARTED=false
#   ROLLOUT_STARTED=false
#   ROLLBACK_ATTEMPTED=false
#   ROLLBACK_SUCCEEDED=false
#   DEPLOY_LOG_FILE=<path>
#   CANDIDATE_DIR=<path>

CAUGHT_SIGNAL=0
IN_EXIT_TRAP=false
ROLLBACK_IN_PROGRESS=false
DEPLOY_LOG_REDIRECTED=false

redirect_deploy_output_to_log() {
  if [[ "${DEPLOY_LOG_REDIRECTED:-false}" == "true" ]]; then
    return 0
  fi
  if [[ -n "${DEPLOY_LOG_FILE:-}" ]]; then
    mkdir -p "$(dirname "$DEPLOY_LOG_FILE")" 2>/dev/null || true
    if exec >>"$DEPLOY_LOG_FILE" 2>&1; then
      DEPLOY_LOG_REDIRECTED=true
    else
      return 1
    fi
  fi
}

attempt_rollback_once() {
  if [[ "${ROLLBACK_ATTEMPTED:-false}" == "true" ]]; then
    return 0
  fi
  ROLLBACK_ATTEMPTED=true
  ROLLBACK_IN_PROGRESS=true
  # FIRST step before ANY rollback output: redirect stdout/stderr to host deploy log once
  # so a severed SSH session (SIGPIPE/EIO) cannot interrupt main-flow or trap rollback.
  redirect_deploy_output_to_log || true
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
  set +e
  trap '' INT TERM HUP PIPE

  local final_rc="$orig_rc"
  if (( CAUGHT_SIGNAL > 0 )); then
    final_rc=$(( 128 + CAUGHT_SIGNAL ))
  fi

  if [[ "${PROMOTED:-false}" != "true" ]]; then
    if [[ "${ROLLOUT_STARTED:-false}" == "true" && "${ROLLBACK_ATTEMPTED:-false}" != "true" ]]; then
      # FIRST step before ANY output: redirect stdout/stderr to host deploy log so a severed
      # SSH session (SIGPIPE) cannot interrupt reconciliation or rollback.
      redirect_deploy_output_to_log
      if [[ "${PROMOTION_STARTED:-false}" == "true" ]] && declare -F run_reconcile_promotion >/dev/null 2>&1; then
        local reconcile_rc=0 reconcile_state=""
        reconcile_state="$(run_reconcile_promotion)" || reconcile_rc=$?
        if (( reconcile_rc == 0 )) && [[ "$reconcile_state" == "promoted" ]]; then
          echo "WARNING: Deployment interrupted during promotion, but 'current' already points to candidate release; skipping rollback." >&2
          PROMOTED=true
          if declare -F clear_deploy_in_progress >/dev/null 2>&1; then
            clear_deploy_in_progress || true
          fi
        elif (( reconcile_rc == 0 )) && [[ "$reconcile_state" == "not_promoted" ]]; then
          attempt_rollback_once || true
        else
          echo "ERROR: Deployment interrupted during promotion AND link reconciliation failed (rc=${reconcile_rc}); skipping rollback (manual repair required)." >&2
          ROLLBACK_ATTEMPTED=true
          ROLLBACK_SUCCEEDED=false
        fi
      else
        attempt_rollback_once || true
      fi
    fi

    if [[ "${PROMOTED:-false}" != "true" ]]; then
      if [[ -n "${CANDIDATE_DIR:-}" && -d "$CANDIDATE_DIR" ]]; then
        handle_failed_candidate_hook "${ROLLOUT_STARTED:-false}" "${ROLLBACK_SUCCEEDED:-false}" || true
      fi

      if [[ "${ROLLBACK_SUCCEEDED:-false}" == "true" || "${ROLLOUT_STARTED:-false}" != "true" ]]; then
        if declare -F clear_deploy_in_progress >/dev/null 2>&1; then
          clear_deploy_in_progress || true
        fi
      fi
    fi
  fi

  exit "$final_rc"
}

init_deploy_traps() {
  CAUGHT_SIGNAL=0
  IN_EXIT_TRAP=false
  ROLLBACK_IN_PROGRESS=false
  DEPLOY_LOG_REDIRECTED=false
  trap 'on_deploy_signal 2' INT
  trap 'on_deploy_signal 15' TERM
  trap 'on_deploy_signal 1' HUP
  trap 'on_deploy_signal 13' PIPE
  trap 'on_deploy_exit' EXIT
}

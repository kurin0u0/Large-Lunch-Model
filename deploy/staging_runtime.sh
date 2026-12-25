#!/usr/bin/env bash
# Sourceable runtime helpers for deploy/staging.sh (astra-R4-P1-2, astra-R4-P1-3, astra-R5-P1-1, P2-6, P2-7).
# Contains zero top-level side effects so unit tests can source this file directly without Docker.

# Reject any test-only environment variables before any Docker or backup action runs (astra-R4-P1-3, astra-R5-P2-7).
reject_staging_test_env_vars() {
  local exported_vars var val
  if ! exported_vars="$(compgen -e)"; then
    echo "ERROR: Failed to enumerate exported environment variables (compgen -e)." >&2
    return 2
  fi
  while IFS= read -r var; do
    [[ -z "$var" ]] && continue
    case "$var" in
      BACKUP_TEST_*|BACKUP_DIRECT_MYSQL_*|RESTORE_DRILL_DIRECT_MYSQL_*|INIT_DB_DIRECT_MYSQL_*|INIT_DB_TEST_*)
        val="${!var:-}"
        if [[ -n "$val" ]]; then
          echo "ERROR: Refusing staging deployment with test-only environment variable '${var}' set." >&2
          return 2
        fi
        ;;
    esac
  done <<< "$exported_vars"
  for var in \
    BACKUP_TEST_PRINT_EFFECTIVE_CONFIG \
    BACKUP_TEST_EMIT_SNAPSHOT_ONLY \
    BACKUP_TEST_MANIFEST_OUT \
    BACKUP_TEST_ARCHIVE_NAME \
    BACKUP_TEST_ARCHIVE_SHA256 \
    BACKUP_DIRECT_MYSQL_HOST \
    BACKUP_DIRECT_MYSQL_PORT \
    BACKUP_DIRECT_MYSQL_USER \
    BACKUP_DIRECT_MYSQL_DB \
    RESTORE_DRILL_DIRECT_MYSQL_HOST \
    RESTORE_DRILL_DIRECT_MYSQL_PORT \
    RESTORE_DRILL_DIRECT_MYSQL_USER \
    INIT_DB_DIRECT_MYSQL_HOST \
    INIT_DB_DIRECT_MYSQL_PORT \
    INIT_DB_TEST_FAIL_PROBE_CLEANUP; do
    val="${!var:-}"
    if [[ -n "$val" ]]; then
      echo "ERROR: Refusing staging deployment with test-only shell variable '${var}' set." >&2
      return 2
    fi
  done
  return 0
}

# Signal and EXIT trap lifecycle for rollout rollback (astra-R4-P1-2, astra-R5-P1-1, astra-R5-P2-6).
# Caller defines:
#   - do_rollback()                 (returns 0 on rollback success, non-0 on failure)
#   - handle_failed_candidate_hook() (args: <rollout_started> <rollback_succeeded>)
#   - clear_deploy_in_progress()    (optional; removes persistent .deploy-in-progress marker for current candidate)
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
IN_PROGRESS_CLEARED=false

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

clear_deploy_in_progress_once() {
  if [[ "${IN_PROGRESS_CLEARED:-false}" == "true" ]]; then
    return 0
  fi
  if declare -F clear_deploy_in_progress >/dev/null 2>&1; then
    local clear_rc=0
    clear_deploy_in_progress || clear_rc=$?
    if (( clear_rc == 0 )); then
      IN_PROGRESS_CLEARED=true
      return 0
    fi
    echo "ERROR: Failed to clear .deploy-in-progress marker (rc=${clear_rc}); manual check required." >&2
    return "$clear_rc"
  fi
  return 0
}

attempt_rollback_once() {
  if [[ "${ROLLBACK_ATTEMPTED:-false}" == "true" ]]; then
    return 0
  fi
  # Enter signal-protected state BEFORE marking ROLLBACK_ATTEMPTED so a signal landing between
  # the two assignments can never skip rollback (astra-R5-P1-1).
  ROLLBACK_IN_PROGRESS=true
  ROLLBACK_ATTEMPTED=true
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

  local clear_rc=0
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
        clear_rc=0
        clear_deploy_in_progress_once || clear_rc=$?
        if (( clear_rc != 0 && final_rc == 0 )); then
          final_rc="$clear_rc"
        fi
      fi
    fi
  fi

  # Unified post-promotion marker cleanup (closes PROMOTED=true -> clear window, astra-R5-P2-6).
  if [[ "${PROMOTED:-false}" == "true" ]]; then
    clear_rc=0
    clear_deploy_in_progress_once || clear_rc=$?
    if (( clear_rc != 0 && final_rc == 0 )); then
      final_rc="$clear_rc"
    fi
  fi

  exit "$final_rc"
}

init_deploy_traps() {
  CAUGHT_SIGNAL=0
  IN_EXIT_TRAP=false
  ROLLBACK_IN_PROGRESS=false
  DEPLOY_LOG_REDIRECTED=false
  IN_PROGRESS_CLEARED=false
  trap 'on_deploy_signal 2' INT
  trap 'on_deploy_signal 15' TERM
  trap 'on_deploy_signal 1' HUP
  trap 'on_deploy_signal 13' PIPE
  trap 'on_deploy_exit' EXIT
}

#!/usr/bin/env bash
# Phase 1 VPS bootstrap & security baseline (requires zero Cloudflare setup).
# Prepares Linux x86_64 host per docs/05-delivery/deployment-requirements.md:
#   - Audits architecture, RAM, disk, Docker Engine + Compose v2, and SSH hardening status
#   - Enforces UFW default-deny incoming with zero public business ports (optionally preserving co-hosted rules)
#   - Optionally creates dedicated non-root deploy user (docker group, locked password, no sudo) and sets ownership
#   - Creates /opt/large-lunch/{env,staging,backups,keys,logs} with strict permissions
#   - Generates distinct random >=32-byte credentials without overwriting existing env files
#   - Validates cross-file credential consistency when existing env files are preserved
#   - Leaves Phase 2 auth/Turnstile/SMTP fields blank so AuthSettings.java fails closed until configured
#   - Never generates backup private keys on the host (accepts operator-supplied public key/cert only)
#   - Optionally applies a versioned host.env memory profile (4gb / 2.4gb) and installs backup cron
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

DRY_RUN=false
SKIP_UFW=false
UFW_PRESERVE_EXISTING=false
SSH_PORT=22
LUNCH_ROOT="/opt/large-lunch"
EDGE_NETWORK="large-lunch-edge"
DB_NAME="large_lunch_staging"
DEPLOY_USER=""
MEMORY_PROFILE=""
BACKUP_PUBLIC_KEY_SRC=""
INSTALL_CRON=false

usage() {
  cat <<'EOF'
Usage: deploy/bootstrap-vps.sh [options]
  --dry-run                     Audit host and print planned actions without changing system state
  --skip-ufw                    Skip UFW firewall changes (e.g. when managed by external security group)
  --ufw-preserve-existing       Keep existing non-business UFW rules (for co-hosted services) while closing
                                business ports 80/443/3000/8080/8000/3306/6379 TCP and enforcing default deny
  --ssh-port <port>             SSH port to allow in UFW (default: 22)
  --root <dir>                  Base deployment directory (default: /opt/large-lunch)
  --edge-network <name>         External Docker edge network name (default: large-lunch-edge)
  --db-name <name>              MySQL database name (default: large_lunch_staging)
  --deploy-user <user>          Dedicated non-root deploy user to create/configure (docker group, no sudo)
  --memory-profile <4gb|2.4gb>  Install host.env from deploy/profiles/host-<profile>.env if absent
  --backup-public-key <path>    Install off-host generated backup public key (.age) or X.509 cert (.crt/.pem)
  --install-cron                Install /etc/cron.d/large-lunch-backup (daily 16:00 UTC / 03:00 AEDT)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=true; shift ;;
    --skip-ufw) SKIP_UFW=true; shift ;;
    --ufw-preserve-existing) UFW_PRESERVE_EXISTING=true; shift ;;
    --ssh-port) SSH_PORT="$2"; shift 2 ;;
    --root) LUNCH_ROOT="$2"; shift 2 ;;
    --edge-network) EDGE_NETWORK="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    --deploy-user) DEPLOY_USER="$2"; shift 2 ;;
    --memory-profile) MEMORY_PROFILE="$2"; shift 2 ;;
    --backup-public-key) BACKUP_PUBLIC_KEY_SRC="$2"; shift 2 ;;
    --install-cron) INSTALL_CRON=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ "$SSH_PORT" =~ ^[0-9]+$ ]] && (( SSH_PORT >= 1 && SSH_PORT <= 65535 )) || {
  echo "Invalid SSH port: $SSH_PORT" >&2; exit 2
}
[[ "$DB_NAME" =~ ^[A-Za-z_][A-Za-z0-9_]{0,31}$ ]] || {
  echo "Invalid DB_NAME: $DB_NAME" >&2; exit 2
}
if [[ -n "$DEPLOY_USER" ]] && [[ ! "$DEPLOY_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
  echo "Invalid deploy user name: $DEPLOY_USER" >&2; exit 2
fi
if [[ -n "$MEMORY_PROFILE" ]] && [[ "$MEMORY_PROFILE" != "4gb" && "$MEMORY_PROFILE" != "2.4gb" ]]; then
  echo "Invalid --memory-profile '$MEMORY_PROFILE' (use '4gb' or '2.4gb')" >&2; exit 2
fi
if [[ -n "$BACKUP_PUBLIC_KEY_SRC" ]]; then
  [[ -r "$BACKUP_PUBLIC_KEY_SRC" ]] || { echo "Unreadable --backup-public-key: $BACKUP_PUBLIC_KEY_SRC" >&2; exit 2; }
  if grep -Eq 'PRIVATE KEY|AGE-SECRET-KEY' "$BACKUP_PUBLIC_KEY_SRC"; then
    echo "ERROR: Refusing to install a PRIVATE key on the staging host! Pass only the public key/cert." >&2
    exit 2
  fi
fi

rand_secret() {
  openssl rand -base64 36 | tr '+/' '-_' | tr -d '=\n'
}

ENV_FILE_TOOL="$REPO_ROOT/scripts/ops/env_file.py"
[[ -r "$ENV_FILE_TOOL" ]] || { echo "ERROR: Missing readable env parser: $ENV_FILE_TOOL" >&2; exit 2; }

read_env_val() {
  local file="$1" key="$2"
  python3 "$ENV_FILE_TOOL" get "$file" "$key"
}

echo "=== 1. Host Prerequisites Audit ==="
ARCH="$(uname -m)"
OS="$(uname -s)"
echo "OS/Arch: $OS / $ARCH"
if [[ "$OS" != "Linux" ]]; then
  echo "WARNING: Target staging host must be Linux (current: $OS)." >&2
fi
if [[ "$ARCH" != "x86_64" ]]; then
  echo "WARNING: Expected x86_64 (amd64) to match deploy.yml builds (current: $ARCH)." >&2
fi

if [[ -r /proc/meminfo ]]; then
  MEM_MIB=$(awk '/^MemTotal:/ { printf "%d", $2 / 1024 }' /proc/meminfo)
  SWAP_MIB=$(awk '/^SwapTotal:/ { printf "%d", $2 / 1024 }' /proc/meminfo)
  echo "Memory: ${MEM_MIB} MiB RAM, ${SWAP_MIB} MiB Swap"
  if (( MEM_MIB < 3500 )); then
    echo "WARNING: Less than 4 GB RAM detected (${MEM_MIB} MiB). Consider --memory-profile 2.4gb and verify full-stack load headroom." >&2
  fi
fi

df -h / | awk 'NR==1 || NR==2 { print }'

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not installed" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "ERROR: docker compose v2 not installed" >&2; exit 1; }
command -v openssl >/dev/null 2>&1 || { echo "ERROR: openssl not installed" >&2; exit 1; }
echo "Docker: $(docker --version)"
echo "Compose: $(docker compose version)"

echo "=== 2. SSH Hardening Audit ==="
if [[ -r /etc/ssh/sshd_config ]]; then
  if grep -Eq '^[[:space:]]*PasswordAuthentication[[:space:]]+yes' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null; then
    echo "WARNING: SSH PasswordAuthentication appears enabled. Disable password auth after verifying key auth." >&2
  else
    echo "SSH PasswordAuthentication check: OK (not explicitly enabled)."
  fi
  if grep -Eq '^[[:space:]]*PermitRootLogin[[:space:]]+yes' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null; then
    echo "WARNING: PermitRootLogin yes detected. Set PermitRootLogin prohibit-password or no." >&2
  fi
fi

echo "=== 3. UFW Firewall (Zero Public Business Ports) ==="
if [[ "$SKIP_UFW" == "true" ]]; then
  echo "Skipping UFW per --skip-ufw. Ensure ports 80/443/3000/8080/8000/3306/6379 are blocked externally."
elif command -v ufw >/dev/null 2>&1; then
  non_project_containers="$(docker ps --format '{{.Names}}' 2>/dev/null | grep -Ev '^(large-lunch-staging[-_]|$)' || true)"
  if [[ -n "$non_project_containers" && "$UFW_PRESERVE_EXISTING" != "true" ]]; then
    echo "WARNING: Existing non-project containers detected on host. Refusing blind UFW change; re-run with --ufw-preserve-existing (keeps co-hosted rules while closing business ports) or --skip-ufw." >&2
    exit 1
  fi
  if [[ "$DRY_RUN" == "true" ]]; then
    if [[ "$UFW_PRESERVE_EXISTING" == "true" ]]; then
      echo "[dry-run] Would configure UFW (preserve-existing mode): default deny incoming, allow ${SSH_PORT}/tcp, remove business TCP ports 80/443/3000/8080/8000/3306/6379 without touching other rules"
    else
      echo "[dry-run] Would configure UFW: default deny incoming, default allow outgoing, allow ${SSH_PORT}/tcp and remove business ports 80/443/3000/8080/8000/3306/6379"
    fi
  else
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow "${SSH_PORT}/tcp" comment 'Large-Lunch SSH management only'
    for port in 80 443 3000 8080 8000 3306 6379; do
      if [[ "$port" != "$SSH_PORT" ]]; then
        ufw delete allow "${port}/tcp" >/dev/null 2>&1 || true
        if [[ "$UFW_PRESERVE_EXISTING" != "true" ]]; then
          ufw delete allow "${port}" >/dev/null 2>&1 || true
        fi
      fi
    done
    ufw --force enable
    ufw status verbose
  fi
else
  echo "WARNING: ufw not installed. Install ufw or configure host firewall to deny all ports except SSH ${SSH_PORT}." >&2
fi

echo "=== 4. Deploy User, Directory Layout & External Docker Edge Network ==="
if [[ -n "$DEPLOY_USER" ]]; then
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "[dry-run] Would ensure non-root user '$DEPLOY_USER' (locked password, docker group, no sudo) owns $LUNCH_ROOT subdirectories"
  else
    if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
      useradd --system --create-home --shell /bin/bash "$DEPLOY_USER"
      passwd -l "$DEPLOY_USER" >/dev/null 2>&1 || true
      echo "Created system deploy user: $DEPLOY_USER (locked password, no sudo)"
    fi
    usermod -aG docker "$DEPLOY_USER"
  fi
fi

if [[ "$DRY_RUN" == "true" ]]; then
  echo "[dry-run] Would create $LUNCH_ROOT/{env,staging,backups,keys,logs} and Docker network $EDGE_NETWORK"
else
  mkdir -p "$LUNCH_ROOT/env" "$LUNCH_ROOT/staging" "$LUNCH_ROOT/backups" "$LUNCH_ROOT/keys" "$LUNCH_ROOT/logs"
  chmod 755 "$LUNCH_ROOT" "$LUNCH_ROOT/staging" "$LUNCH_ROOT/logs"
  chmod 700 "$LUNCH_ROOT/env" "$LUNCH_ROOT/backups" "$LUNCH_ROOT/keys"
  if ! docker network inspect "$EDGE_NETWORK" >/dev/null 2>&1; then
    docker network create --driver bridge "$EDGE_NETWORK"
  else
    echo "Docker network $EDGE_NETWORK already exists."
  fi
fi

echo "=== 5. Least-Privilege Environment Files (no overwrite) ==="
ENV_DIR="$LUNCH_ROOT/env"
if [[ "$DRY_RUN" == "true" ]]; then
  echo "[dry-run] Would generate missing env files in $ENV_DIR with chmod 600 (Phase 2 fields blank -> fail closed)"
  if [[ -n "$MEMORY_PROFILE" ]]; then
    echo "[dry-run] Would install $ENV_DIR/host.env from deploy/profiles/host-${MEMORY_PROFILE}.env (chmod 600)"
  fi
else
  MYSQL_ROOT_PASSWORD="$(rand_secret)"
  REDIS_PASSWORD="$(rand_secret)"
  DB_MIGRATION_PASSWORD="$(rand_secret)"
  DB_APP_PASSWORD="$(rand_secret)"
  DB_BACKUP_PASSWORD="$(rand_secret)"
  DB_MONITOR_PASSWORD="$(rand_secret)"
  JWT_SIGNING_SECRET="$(rand_secret)"
  JAVA_TO_AI_TOKEN="$(rand_secret)"
  AI_TO_JAVA_TOKEN="$(rand_secret)"

  if [[ ! -e "$ENV_DIR/mysql.env" ]]; then
    cat > "$ENV_DIR/mysql.env" <<EOF
MYSQL_DATABASE=${DB_NAME}
MYSQL_ROOT_PASSWORD=${MYSQL_ROOT_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/mysql.env"
    echo "Created $ENV_DIR/mysql.env"
  else
    DB_NAME="$(read_env_val "$ENV_DIR/mysql.env" MYSQL_DATABASE)"
    echo "Preserved existing $ENV_DIR/mysql.env (DB_NAME=${DB_NAME})"
  fi

  if [[ ! -e "$ENV_DIR/redis.env" ]]; then
    cat > "$ENV_DIR/redis.env" <<EOF
REDIS_PASSWORD=${REDIS_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/redis.env"
    echo "Created $ENV_DIR/redis.env"
  else
    REDIS_PASSWORD="$(read_env_val "$ENV_DIR/redis.env" REDIS_PASSWORD)"
    echo "Preserved existing $ENV_DIR/redis.env"
  fi

  if [[ ! -e "$ENV_DIR/migration.env" ]]; then
    cat > "$ENV_DIR/migration.env" <<EOF
DB_NAME=${DB_NAME}
DB_MIGRATION_USER=llm_migrator
DB_MIGRATION_PASSWORD=${DB_MIGRATION_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/migration.env"
    echo "Created $ENV_DIR/migration.env"
  else
    echo "Preserved existing $ENV_DIR/migration.env"
  fi

  if [[ ! -e "$ENV_DIR/backup-db.env" ]]; then
    cat > "$ENV_DIR/backup-db.env" <<EOF
DB_NAME=${DB_NAME}
DB_BACKUP_USER=llm_backup
DB_BACKUP_PASSWORD=${DB_BACKUP_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/backup-db.env"
    echo "Created $ENV_DIR/backup-db.env"
  else
    echo "Preserved existing $ENV_DIR/backup-db.env"
  fi

  if [[ ! -e "$ENV_DIR/monitor-db.env" ]]; then
    cat > "$ENV_DIR/monitor-db.env" <<EOF
DB_NAME=${DB_NAME}
DB_MONITOR_USER=llm_monitor
DB_MONITOR_PASSWORD=${DB_MONITOR_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/monitor-db.env"
    echo "Created $ENV_DIR/monitor-db.env"
  else
    echo "Preserved existing $ENV_DIR/monitor-db.env"
  fi

  if [[ ! -e "$ENV_DIR/api.env" ]]; then
    cat > "$ENV_DIR/api.env" <<EOF
DB_NAME=${DB_NAME}
DB_APP_USER=llm_app
DB_APP_PASSWORD=${DB_APP_PASSWORD}
REDIS_PASSWORD=${REDIS_PASSWORD}
JWT_SIGNING_SECRET=${JWT_SIGNING_SECRET}
JWT_KEY_ID=v1
JAVA_TO_AI_TOKEN=${JAVA_TO_AI_TOKEN}
AI_TO_JAVA_TOKEN=${AI_TO_JAVA_TOKEN}
AI_PROVIDER=mock
# --- Phase 2 required before starting APP_ENV=staging ---
# Intentionally left blank so AuthSettings.java and deploy/staging.sh fail closed until filled.
# Fill real staging domain, live Cloudflare Turnstile secret, and production SMTP credentials:
AUTH_ALLOWED_ORIGINS=
TURNSTILE_ALLOWED_HOSTNAMES=
TURNSTILE_SECRET_KEY=
MAIL_FROM_ADDRESS=
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
EOF
    chmod 600 "$ENV_DIR/api.env"
    echo "Created $ENV_DIR/api.env (Phase 2 fields left blank -> fail closed until configured)"
  else
    JAVA_TO_AI_TOKEN="$(read_env_val "$ENV_DIR/api.env" JAVA_TO_AI_TOKEN)"
    AI_TO_JAVA_TOKEN="$(read_env_val "$ENV_DIR/api.env" AI_TO_JAVA_TOKEN)"
    echo "Preserved existing $ENV_DIR/api.env"
  fi

  if [[ ! -e "$ENV_DIR/ai.env" ]]; then
    cat > "$ENV_DIR/ai.env" <<EOF
JAVA_TO_AI_TOKEN=${JAVA_TO_AI_TOKEN}
AI_TO_JAVA_TOKEN=${AI_TO_JAVA_TOKEN}
AI_PROVIDER=mock
# Only enable after source license approval (D3); keep AI_PROVIDER synchronized in BOTH api.env and ai.env:
# AI_ALLOW_EXTERNAL=true
# OPENAI_API_KEY=
# OPENAI_MODEL=gpt-4.1-mini-2025-04-14
# OPENAI_MODEL_ALLOWLIST=["gpt-4.1-mini-2025-04-14"]
EOF
    chmod 600 "$ENV_DIR/ai.env"
    echo "Created $ENV_DIR/ai.env"
  else
    echo "Preserved existing $ENV_DIR/ai.env"
  fi

  if [[ -n "$MEMORY_PROFILE" ]]; then
    PROFILE_SRC="$SCRIPT_DIR/profiles/host-${MEMORY_PROFILE}.env"
    [[ -r "$PROFILE_SRC" ]] || { echo "ERROR: Missing profile template $PROFILE_SRC" >&2; exit 2; }
    if [[ ! -e "$ENV_DIR/host.env" ]]; then
      install -m 600 "$PROFILE_SRC" "$ENV_DIR/host.env"
      echo "Installed $ENV_DIR/host.env from deploy/profiles/host-${MEMORY_PROFILE}.env"
    else
      echo "Preserved existing $ENV_DIR/host.env"
    fi
  fi

  # Cross-file credential consistency audit (catches stale REDIS_PASSWORD or token drift on existing hosts)
  echo "=== 5b. Cross-File Credential Consistency Check ==="
  for chk_env in mysql redis migration backup-db monitor-db api ai; do
    python3 "$ENV_FILE_TOOL" check "$ENV_DIR/${chk_env}.env"
  done
  api_redis_pw="$(read_env_val "$ENV_DIR/api.env" REDIS_PASSWORD 2>/dev/null || true)"
  if [[ -z "$api_redis_pw" || "$api_redis_pw" != "$REDIS_PASSWORD" ]]; then
    echo "ERROR: REDIS_PASSWORD in $ENV_DIR/api.env is missing or does not match $ENV_DIR/redis.env!" >&2
    echo "       Synchronize REDIS_PASSWORD explicitly across redis.env and api.env before starting services." >&2
    exit 3
  fi
  mig_db="$(read_env_val "$ENV_DIR/migration.env" DB_NAME 2>/dev/null || true)"
  api_db="$(read_env_val "$ENV_DIR/api.env" DB_NAME 2>/dev/null || true)"
  bak_db="$(read_env_val "$ENV_DIR/backup-db.env" DB_NAME 2>/dev/null || true)"
  mon_db="$(read_env_val "$ENV_DIR/monitor-db.env" DB_NAME 2>/dev/null || true)"
  if [[ "$mig_db" != "$DB_NAME" || "$api_db" != "$DB_NAME" || "$bak_db" != "$DB_NAME" || "$mon_db" != "$DB_NAME" ]]; then
    echo "ERROR: DB_NAME mismatch across mysql.env ($DB_NAME), migration.env ($mig_db), api.env ($api_db), backup-db.env ($bak_db), and monitor-db.env ($mon_db)!" >&2
    exit 3
  fi
  ai_j2a="$(read_env_val "$ENV_DIR/ai.env" JAVA_TO_AI_TOKEN 2>/dev/null || true)"
  ai_a2j="$(read_env_val "$ENV_DIR/ai.env" AI_TO_JAVA_TOKEN 2>/dev/null || true)"
  if [[ "$ai_j2a" != "$JAVA_TO_AI_TOKEN" || "$ai_a2j" != "$AI_TO_JAVA_TOKEN" ]]; then
    echo "ERROR: JAVA_TO_AI_TOKEN or AI_TO_JAVA_TOKEN mismatch between api.env and ai.env!" >&2
    exit 3
  fi
  echo "Cross-file consistency check: OK."

  echo "=== 6. Asymmetric Backup Public Key (Off-Host Keygen Only) ==="
  KEY_DIR="$LUNCH_ROOT/keys"
  CRYPTO_MODE="openssl-cms"
  PUB_KEY="$KEY_DIR/backup-public.crt"

  if [[ -n "$BACKUP_PUBLIC_KEY_SRC" ]]; then
    case "$BACKUP_PUBLIC_KEY_SRC" in
      *.age)
        CRYPTO_MODE="age"
        PUB_KEY="$KEY_DIR/backup-public.age"
        ;;
      *.crt|*.pem)
        CRYPTO_MODE="openssl-cms"
        PUB_KEY="$KEY_DIR/backup-public.crt"
        ;;
      *)
        echo "ERROR: Unrecognized public key extension '$BACKUP_PUBLIC_KEY_SRC' (expected .age, .crt, or .pem)" >&2
        exit 2
        ;;
    esac
    install -m 644 "$BACKUP_PUBLIC_KEY_SRC" "$PUB_KEY"
    echo "Installed operator-supplied backup public key to $PUB_KEY (mode=${CRYPTO_MODE})"
  elif [[ -r "$KEY_DIR/backup-public.age" ]]; then
    CRYPTO_MODE="age"
    PUB_KEY="$KEY_DIR/backup-public.age"
    echo "Found existing backup public key: $PUB_KEY"
  elif [[ -r "$KEY_DIR/backup-public.crt" ]]; then
    CRYPTO_MODE="openssl-cms"
    PUB_KEY="$KEY_DIR/backup-public.crt"
    echo "Found existing backup public cert: $PUB_KEY"
  else
    echo "NOTICE: No backup public key installed yet (private keys are NEVER generated on the VPS)."
    echo "        Generate a keypair on your offline operator workstation via:"
    echo "          bash scripts/backup/generate-backup-keypair.sh --out-dir ./backup-keys"
    echo "        Store the private key offline, then copy ONLY the public key/cert to $PUB_KEY (chmod 644)."
  fi

  if [[ ! -e "$ENV_DIR/backup.env" ]]; then
    cat > "$ENV_DIR/backup.env" <<EOF
BACKUP_CRYPTO=${CRYPTO_MODE}
BACKUP_PUBLIC_KEY=${PUB_KEY}
BACKUP_DIR=${LUNCH_ROOT}/backups
LOCAL_RETENTION_DAYS=3
R2_RETENTION_DAYS=7
# --- Phase 2: enable once Cloudflare R2 bucket llm-staging-backups + rclone remote exist ---
# Use a dedicated prefix separate from deletion/revocation audit archives:
# R2_REMOTE=r2:llm-staging-backups/mysql
EOF
    chmod 600 "$ENV_DIR/backup.env"
    echo "Created $ENV_DIR/backup.env (mode=${CRYPTO_MODE})"
  else
    echo "Preserved existing $ENV_DIR/backup.env"
  fi

  if [[ -n "$DEPLOY_USER" ]]; then
    echo "=== 7. Ownership & Non-Root Permission Verification ==="
    chown -R "${DEPLOY_USER}:${DEPLOY_USER}" \
      "$LUNCH_ROOT/env" "$LUNCH_ROOT/staging" "$LUNCH_ROOT/backups" "$LUNCH_ROOT/keys" "$LUNCH_ROOT/logs"
    chmod 755 "$LUNCH_ROOT" "$LUNCH_ROOT/staging" "$LUNCH_ROOT/logs"
    chmod 700 "$LUNCH_ROOT/env" "$LUNCH_ROOT/backups" "$LUNCH_ROOT/keys"
    find "$ENV_DIR" -maxdepth 1 -type f -name '*.env' -exec chmod 600 {} +
    if su - "$DEPLOY_USER" -c "test -r '$ENV_DIR/api.env' && test -w '$LUNCH_ROOT/backups' && test -w '$LUNCH_ROOT/staging'"; then
      echo "Deploy user ($DEPLOY_USER) ownership & permission pre-check: OK."
    else
      echo "ERROR: Deploy user ($DEPLOY_USER) failed permission pre-check on $LUNCH_ROOT!" >&2
      exit 1
    fi
  fi

  if [[ "$INSTALL_CRON" == "true" ]]; then
    echo "=== 8. Install Backup Cron ==="
    CRON_USER="${DEPLOY_USER:-root}"
    BACKUP_SCRIPT="$REPO_ROOT/scripts/backup/backup-mysql.sh"
    cat > /etc/cron.d/large-lunch-backup <<EOF
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
LUNCH_ROOT=${LUNCH_ROOT}
LUNCH_ENV_DIR=${ENV_DIR}
0 16 * * * ${CRON_USER} ${BACKUP_SCRIPT} >> ${LUNCH_ROOT}/logs/backup.log 2>&1
EOF
    chmod 644 /etc/cron.d/large-lunch-backup
    echo "Installed /etc/cron.d/large-lunch-backup (user=${CRON_USER}, daily 16:00 UTC / 03:00 AEDT)"
  fi
fi

echo "=== Bootstrap complete ==="
echo "Next Phase 1 steps (still zero Cloudflare):"
echo "  1. If not installed yet, generate backup keypair OFF-HOST (scripts/backup/generate-backup-keypair.sh) and upload ONLY the public key/cert."
echo "  2. Start MySQL & Redis, then run: deploy/init-db-users.sh --phase pre-migrate"
echo "  3. Run one-shot Flyway migration container as llm_migrator, then run: deploy/init-db-users.sh --phase post-migrate"
echo "  4. Execute scripts/backup/backup-mysql.sh and scripts/backup/restore-drill.sh (off-host or with temporary offline key)."
echo "  5. Do NOT register a public-repo self-hosted runner until Owner approves the deployment channel decision (see ADR 0026)."

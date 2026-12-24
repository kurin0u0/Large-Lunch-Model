#!/usr/bin/env bash
# Phase 1 VPS bootstrap & security baseline (requires zero Cloudflare setup).
# Prepares Linux x86_64 VPS (>= 4 GB RAM) per docs/05-delivery/deployment-requirements.md:
#   - Audits architecture, RAM, disk, Docker Engine + Compose v2, and SSH password-auth status
#   - Enforces UFW default-deny incoming with zero public business ports (SSH only)
#   - Creates /opt/large-lunch/{env,staging,backups,keys,logs} with strict permissions
#   - Generates distinct random >=32-byte credentials without overwriting existing env files
#   - Generates asymmetric backup encryption keypair (age if installed, else OpenSSL CMS)
#   - Creates isolated external Docker network large-lunch-edge
set -euo pipefail
umask 077

DRY_RUN=false
SKIP_UFW=false
SSH_PORT=22
LUNCH_ROOT="/opt/large-lunch"
EDGE_NETWORK="large-lunch-edge"
DB_NAME="large_lunch_staging"

usage() {
  cat <<'EOF'
Usage: deploy/bootstrap-vps.sh [options]
  --dry-run             Audit host and print planned actions without changing system state
  --skip-ufw            Skip UFW firewall changes (e.g. when managed by external security group)
  --ssh-port <port>     SSH port to allow in UFW (default: 22)
  --root <dir>          Base deployment directory (default: /opt/large-lunch)
  --edge-network <name> External Docker edge network name (default: large-lunch-edge)
  --db-name <name>      MySQL database name (default: large_lunch_staging)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=true; shift ;;
    --skip-ufw) SKIP_UFW=true; shift ;;
    --ssh-port) SSH_PORT="$2"; shift 2 ;;
    --root) LUNCH_ROOT="$2"; shift 2 ;;
    --edge-network) EDGE_NETWORK="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ "$SSH_PORT" =~ ^[0-9]+$ ]] && (( SSH_PORT >= 1 && SSH_PORT <= 65535 )) || {
  echo "Invalid SSH port: $SSH_PORT" >&2; exit 2
}

rand_secret() {
  openssl rand -base64 36 | tr '+/' '-_' | tr -d '=\n'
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
    echo "WARNING: Less than 4 GB RAM detected (${MEM_MIB} MiB). Spec §4.1 recommends >= 4 GB RAM." >&2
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
    echo "WARNING: SSH PasswordAuthentication appears enabled. Disable password login after verifying key auth!" >&2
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
  if docker ps --format '{{.Names}}' 2>/dev/null | grep -Evq '^(large-lunch-staging[-_]|$)' && [[ "${UFW_ALLOW_COHOSTED:-false}" != "true" ]]; then
    echo "WARNING: Existing non-project containers detected on host. Refusing blind UFW change; re-run with --skip-ufw or review firewall rules so co-hosted services remain intact." >&2
    exit 1
  fi
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "[dry-run] Would configure UFW: default deny incoming, default allow outgoing, allow ${SSH_PORT}/tcp only"
  else
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow "${SSH_PORT}/tcp" comment 'Large-Lunch SSH management only'
    for port in 80 443 3000 8080 8000 3306 6379; do
      if [[ "$port" != "$SSH_PORT" ]]; then
        ufw delete allow "${port}/tcp" >/dev/null 2>&1 || true
        ufw delete allow "${port}" >/dev/null 2>&1 || true
      fi
    done
    ufw --force enable
    ufw status verbose
  fi
else
  echo "WARNING: ufw not installed. Install ufw or configure host firewall to deny all ports except SSH ${SSH_PORT}." >&2
fi

echo "=== 4. Directory Layout & External Docker Edge Network ==="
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
  echo "[dry-run] Would generate missing env files in $ENV_DIR with chmod 600"
else
  MYSQL_ROOT_PASSWORD="$(rand_secret)"
  REDIS_PASSWORD="$(rand_secret)"
  DB_MIGRATION_PASSWORD="$(rand_secret)"
  DB_APP_PASSWORD="$(rand_secret)"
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
    echo "Preserved existing $ENV_DIR/mysql.env"
  fi

  if [[ ! -e "$ENV_DIR/redis.env" ]]; then
    cat > "$ENV_DIR/redis.env" <<EOF
REDIS_PASSWORD=${REDIS_PASSWORD}
EOF
    chmod 600 "$ENV_DIR/redis.env"
    echo "Created $ENV_DIR/redis.env"
  else
    REDIS_PASSWORD="$(awk -F= '$1=="REDIS_PASSWORD"{sub(/^[^=]*=/,"");print;exit}' "$ENV_DIR/redis.env")"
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
# --- Phase 2 required before starting APP_ENV=staging (enforced by AuthSettings.java) ---
AUTH_ALLOWED_ORIGINS=https://staging.example.com
TURNSTILE_ALLOWED_HOSTNAMES=staging.example.com
TURNSTILE_SECRET_KEY=PHASE2_REPLACE_WITH_LIVE_TURNSTILE_SECRET
MAIL_FROM_ADDRESS=no-reply@mail.example.com
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_USERNAME=resend
SMTP_PASSWORD=PHASE2_REPLACE_WITH_SMTP_PASSWORD
EOF
    chmod 600 "$ENV_DIR/api.env"
    echo "Created $ENV_DIR/api.env (replace PHASE2_REPLACE_* values before Phase 2 rollout)"
  else
    JAVA_TO_AI_TOKEN="$(awk -F= '$1=="JAVA_TO_AI_TOKEN"{sub(/^[^=]*=/,"");print;exit}' "$ENV_DIR/api.env")"
    AI_TO_JAVA_TOKEN="$(awk -F= '$1=="AI_TO_JAVA_TOKEN"{sub(/^[^=]*=/,"");print;exit}' "$ENV_DIR/api.env")"
    echo "Preserved existing $ENV_DIR/api.env"
  fi

  if [[ ! -e "$ENV_DIR/ai.env" ]]; then
    cat > "$ENV_DIR/ai.env" <<EOF
JAVA_TO_AI_TOKEN=${JAVA_TO_AI_TOKEN}
AI_TO_JAVA_TOKEN=${AI_TO_JAVA_TOKEN}
AI_PROVIDER=mock
# Only enable after source license approval (D3):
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

  echo "=== 6. Asymmetric Backup Encryption Keypair ==="
  KEY_DIR="$LUNCH_ROOT/keys"
  if command -v age-keygen >/dev/null 2>&1; then
    CRYPTO_MODE="age"
    PUB_KEY="$KEY_DIR/backup-public.age"
    PRIV_KEY="$KEY_DIR/backup-private.age"
    if [[ ! -e "$PUB_KEY" ]]; then
      age-keygen -o "$PRIV_KEY" >/dev/null 2>&1
      chmod 600 "$PRIV_KEY"
      grep '^# public key:' "$PRIV_KEY" | awk '{print $4}' > "$PUB_KEY"
      chmod 644 "$PUB_KEY"
      echo "IMPORTANT: Copy $PRIV_KEY OFF-HOST to your password manager, then shred/rm it from the VPS!"
    fi
  else
    CRYPTO_MODE="openssl-cms"
    PUB_KEY="$KEY_DIR/backup-public.crt"
    PRIV_KEY="$KEY_DIR/backup-private.key"
    if [[ ! -e "$PUB_KEY" ]]; then
      openssl req -x509 -newkey rsa:4096 -nodes -days 3650 \
        -subj "/CN=large-lunch-staging-backup" \
        -keyout "$PRIV_KEY" -out "$PUB_KEY" >/dev/null 2>&1
      chmod 600 "$PRIV_KEY"
      chmod 644 "$PUB_KEY"
      echo "IMPORTANT: Copy $PRIV_KEY OFF-HOST to your password manager, then shred/rm it from the VPS!"
    fi
  fi

  if [[ ! -e "$ENV_DIR/backup.env" ]]; then
    cat > "$ENV_DIR/backup.env" <<EOF
BACKUP_CRYPTO=${CRYPTO_MODE}
BACKUP_PUBLIC_KEY=${PUB_KEY}
BACKUP_DIR=${LUNCH_ROOT}/backups
LOCAL_RETENTION_DAYS=3
R2_RETENTION_DAYS=7
# --- Phase 2: enable once Cloudflare R2 bucket llm-staging-backups + rclone remote exist ---
# R2_REMOTE=r2:llm-staging-backups
EOF
    chmod 600 "$ENV_DIR/backup.env"
    echo "Created $ENV_DIR/backup.env (mode=${CRYPTO_MODE})"
  else
    echo "Preserved existing $ENV_DIR/backup.env"
  fi
fi

echo "=== Bootstrap complete ==="
echo "Next Phase 1 steps (still zero Cloudflare):"
echo "  1. Copy backup private key off-host and remove it from $LUNCH_ROOT/keys/."
echo "  2. Start MySQL & Redis, then run deploy/init-db-users.sh."
echo "  3. Run Flyway migration container and execute scripts/backup/backup-mysql.sh + restore-drill.sh."
echo "  4. Register dedicated GitHub self-hosted runner (label: large-lunch-staging) if using deploy.yml."

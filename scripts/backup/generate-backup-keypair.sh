#!/usr/bin/env bash
# Generate an asymmetric backup encryption keypair on an OFFLINE operator workstation.
# Store the private key securely offline (e.g. password manager / offline vault);
# upload ONLY the public key/certificate to the staging host (/opt/large-lunch/keys/).
set -euo pipefail
umask 077

OUT_DIR="./large-lunch-backup-keys"
CRYPTO_MODE="auto"

usage() {
  cat <<'EOF'
Usage: scripts/backup/generate-backup-keypair.sh [options]
  --out-dir <dir>              Output directory on operator workstation (default: ./large-lunch-backup-keys)
  --mode <auto|age|openssl-cms> Encryption backend (default: auto -> age if installed, else openssl-cms)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --mode) CRYPTO_MODE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ "$CRYPTO_MODE" == "auto" ]]; then
  if command -v age-keygen >/dev/null 2>&1; then
    CRYPTO_MODE="age"
  else
    CRYPTO_MODE="openssl-cms"
  fi
fi

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR"

case "$CRYPTO_MODE" in
  age)
    command -v age-keygen >/dev/null 2>&1 || { echo "ERROR: age-keygen not found" >&2; exit 2; }
    PRIV_KEY="$OUT_DIR/backup-private.age"
    PUB_KEY="$OUT_DIR/backup-public.age"
    [[ ! -e "$PRIV_KEY" && ! -e "$PUB_KEY" ]] || {
      echo "ERROR: Refusing to overwrite existing keys in $OUT_DIR" >&2; exit 2
    }
    age-keygen -o "$PRIV_KEY" >/dev/null 2>&1
    chmod 600 "$PRIV_KEY"
    grep '^# public key:' "$PRIV_KEY" | awk '{print $4}' > "$PUB_KEY"
    chmod 644 "$PUB_KEY"
    ;;
  openssl-cms)
    command -v openssl >/dev/null 2>&1 || { echo "ERROR: openssl not found" >&2; exit 2; }
    PRIV_KEY="$OUT_DIR/backup-private.key"
    PUB_KEY="$OUT_DIR/backup-public.crt"
    [[ ! -e "$PRIV_KEY" && ! -e "$PUB_KEY" ]] || {
      echo "ERROR: Refusing to overwrite existing keys in $OUT_DIR" >&2; exit 2
    }
    openssl req -x509 -newkey rsa:4096 -nodes -days 3650 \
      -subj "/CN=large-lunch-staging-backup" \
      -keyout "$PRIV_KEY" -out "$PUB_KEY" >/dev/null 2>&1
    chmod 600 "$PRIV_KEY"
    chmod 644 "$PUB_KEY"
    ;;
  *)
    echo "ERROR: Unsupported --mode '$CRYPTO_MODE' (use auto, age, or openssl-cms)" >&2
    exit 2
    ;;
esac

echo "Generated off-host backup keypair (mode=${CRYPTO_MODE}):"
echo "  PRIVATE key (KEEP OFFLINE, NEVER upload to VPS): $PRIV_KEY"
echo "  PUBLIC  key (upload to staging host):            $PUB_KEY"
echo ""
echo "Next: copy ONLY '$PUB_KEY' to the staging host and pass it to:"
echo "  deploy/bootstrap-vps.sh --backup-public-key /path/to/$(basename "$PUB_KEY")"

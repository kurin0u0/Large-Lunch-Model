#!/usr/bin/env bash
# Executed on the protected staging host. Never consume the job's workspace as durable storage.
set -euo pipefail
umask 077
cd "$(dirname "$0")"

: "${API_IMAGE:?}" "${AI_IMAGE:?}" "${WEB_IMAGE:?}"
for ref in "$API_IMAGE" "$AI_IMAGE" "$WEB_IMAGE"; do
  [[ "$ref" =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]] || {
    echo "Refusing non-digest or untrusted image reference: $ref" >&2
    exit 2
  }
done

root="${LUNCH_ROOT:-/opt/large-lunch}"
export LUNCH_ENV_DIR="${LUNCH_ENV_DIR:-$root/env}"
if [[ -r "$LUNCH_ENV_DIR/host.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$LUNCH_ENV_DIR/host.env"
  set +a
fi
for file in mysql redis migration api ai; do
  env_path="$LUNCH_ENV_DIR/$file.env"
  test -s "$env_path" || { echo "Missing or empty env file: $env_path" >&2; exit 3; }
  perms=$(stat -c '%a' "$env_path" 2>/dev/null || stat -f '%Lp' "$env_path")
  if [[ "$perms" != "600" && "$perms" != "400" ]]; then
    echo "Refusing overly permissive env file ($perms): $env_path" >&2
    exit 3
  fi
done

mkdir -p "$root/backups" "$root/staging"
stack=(docker compose -p "${LUNCH_COMPOSE_PROJECT:-large-lunch-staging}" -f "$root/staging/compose.staging.yaml")
install -m 600 compose.staging.yaml "$root/staging/compose.staging.yaml"
install -m 644 nginx.conf "$root/staging/nginx.conf"
install -m 644 ../apps/web/deploy/security-headers.conf "$root/staging/security-headers.conf"

"${stack[@]}" config --quiet
"${stack[@]}" pull api ai web
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis

dump="$root/backups/pre-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
"${stack[@]}" exec -T mysql sh -ec \
  'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysqldump -uroot --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' \
  | gzip > "$dump.part"
gzip -t "$dump.part"
mv "$dump.part" "$dump"

"${stack[@]}" run --rm --no-deps migration

rollout() {
  "${stack[@]}" up -d --wait --wait-timeout 180 --no-deps ai api &&
  "${stack[@]}" up -d --wait --wait-timeout 90 --force-recreate --no-deps web &&
  "${stack[@]}" exec -T web sh -ec '
    wget -qO- http://127.0.0.1:8080/healthz | grep -q "^ok$"
    html=$(wget -S -O - http://127.0.0.1:8080/ 2>&1)
    printf "%s" "$html" | grep -q "<div id=\"root\">"
    printf "%s" "$html" | grep -qi "Content-Security-Policy:"
    printf "%s" "$html" | grep -qi "X-Content-Type-Options: nosniff"
    printf "%s" "$html" | grep -qi "X-Frame-Options: DENY"
    printf "%s" "$html" | grep -qi "Referrer-Policy: strict-origin-when-cross-origin"
    wget -qO- http://127.0.0.1:8080/theme-init.js | grep -q "llm-theme"
    wget -qO- http://127.0.0.1:8080/api/v1/restaurants | grep -q "\"code\":\"OK\""
    wget -qO- http://127.0.0.1:8080/api/v1/agents | grep -q "\"code\":\"OK\""
    for path in internal/v1/agents INTERNAL/v1/agents actuator/health swagger-ui/index.html v3/api-docs doc.html mockServiceWorker.js; do
      wget -S -O /dev/null "http://127.0.0.1:8080/$path" 2>&1 | grep -q "404 Not Found"
    done'
}

if ! rollout; then
  if [[ -s "$root/staging/last-good" ]] && [[ "$(wc -l < "$root/staging/last-good")" -ge 3 ]]; then
    echo 'Rolling application images back to the last verified digests.' >&2
    { read -r API_IMAGE; read -r AI_IMAGE; read -r WEB_IMAGE; } < "$root/staging/last-good"
    export API_IMAGE AI_IMAGE WEB_IMAGE
    rollout
  fi
  exit 1
fi

if [[ -s "$LUNCH_ENV_DIR/tunnel.env" ]]; then
  "${stack[@]}" --profile tunnel up -d --no-deps cloudflared
fi

printf '%s\n%s\n%s\n' "$API_IMAGE" "$AI_IMAGE" "$WEB_IMAGE" > "$root/staging/last-good.tmp"
mv "$root/staging/last-good.tmp" "$root/staging/last-good"

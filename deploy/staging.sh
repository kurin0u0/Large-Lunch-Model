#!/usr/bin/env bash
# Executed on the protected staging host. Never consume the job's workspace as durable storage.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
: "${API_IMAGE:?}" "${AI_IMAGE:?}"
for ref in "$API_IMAGE" "$AI_IMAGE"; do
  [[ "$ref" =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]] || exit 2
done
root=/opt/large-lunch
export LUNCH_ENV_DIR="$root/env"
for file in mysql migration api ai; do
  test -s "$LUNCH_ENV_DIR/$file.env"
done
mkdir -p "$root/backups" "$root/staging"
stack=(docker compose -p large-lunch-staging -f "$root/staging/compose.staging.yaml")
install -m 600 compose.staging.yaml "$root/staging/compose.staging.yaml"
install -m 644 nginx.conf "$root/staging/nginx.conf"
"${stack[@]}" config --quiet
"${stack[@]}" pull api ai nginx
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis
dump="$root/backups/pre-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
"${stack[@]}" exec -T mysql sh -ec 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysqldump -uroot --single-transaction --quick --routines --events --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' | gzip > "$dump.part"
gzip -t "$dump.part"
mv "$dump.part" "$dump"
"${stack[@]}" run --rm --no-deps migration

rollout() {
  "${stack[@]}" up -d --wait --wait-timeout 180 --no-deps ai api &&
  "${stack[@]}" up -d --wait --wait-timeout 90 --force-recreate --no-deps nginx &&
  "${stack[@]}" exec -T nginx sh -ec '
    wget -qO- http://127.0.0.1/api/v1/restaurants | grep -q "\"code\":\"OK\""
    wget -qO- http://127.0.0.1/api/v1/agents | grep -q "\"code\":\"OK\""
    for path in internal/v1/agents actuator/health v3/api-docs; do
      wget -S -O /dev/null "http://127.0.0.1/$path" 2>&1 | grep -q "404 Not Found"
    done'
}
if ! rollout; then
  if [[ -s "$root/staging/last-good" ]]; then
    echo 'Rolling application images back to the last verified digests.' >&2
    { read -r API_IMAGE; read -r AI_IMAGE; } < "$root/staging/last-good"
    rollout
  fi
  exit 1
fi
printf '%s\n%s\n' "$API_IMAGE" "$AI_IMAGE" > "$root/staging/last-good.tmp"
mv "$root/staging/last-good.tmp" "$root/staging/last-good"

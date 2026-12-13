#!/usr/bin/env bash
# Run after services/business-api/./mvnw verify. Only the randomly named stack is removed.
set -euo pipefail
cd "$(dirname "$0")/.."
export LLM_TEST_PROJECT="llm-e2e-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
stack=(docker compose -p "$LLM_TEST_PROJECT" -f compose.yaml -f compose.test.yaml)
cleanup() {
  local status=$?
  if ((status)); then
    "${stack[@]}" ps -a
    "${stack[@]}" logs --tail 60 api api2 ai ai2
  fi
  "${stack[@]}" down --volumes --remove-orphans
}
trap cleanup EXIT
"${stack[@]}" build api api2 ai ai2
"${stack[@]}" up -d --wait --wait-timeout 180 mysql redis mailpit
"${stack[@]}" run --rm --no-deps -e DB_MIGRATION_USER=root -e DB_MIGRATION_PASSWORD=local_root_only \
    -e DB_NAME=large_lunch_local api migrate
"${stack[@]}" up -d --wait --wait-timeout 180
"${stack[@]}" exec -T mysql sh -ec 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD exec mysql -uroot --default-character-set=utf8mb4 large_lunch_local' \
    < services/business-api/llm-bootstrap/src/test/resources/catalog/demo.sql
python3 scripts/backend-e2e.py
# A CD run promotes these exact tested images, never a rebuild after acceptance.
if [[ -n "${BACKEND_RELEASE_TAG:-}" ]]; then
  [[ "$BACKEND_RELEASE_TAG" =~ ^[0-9a-f]{40}$ ]]
  for service in api ai; do
    docker tag "$("${stack[@]}" images -q "$service")" "lunch-$service:$BACKEND_RELEASE_TAG"
  done
fi

#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/zubrika
if [[ "${1:-}" != "--locked" ]]; then
  exec 9>releases/deploy.lock
  flock -w 300 9
fi
candidate=releases/candidate.env
test -f "$candidate"
compose=(docker compose --env-file config/.env --env-file "$candidate")
"${compose[@]}" config -q
# Only pull application digests missing on this VPS. PostgreSQL upgrade is a separate maintenance operation.
"${compose[@]}" pull --policy missing backend frontend
# PROD policy changes require recreation once; never silently upgrade PostgreSQL.
if grep -qx 'APP_ENV=prod' "$candidate" && grep -q 'compose.prod.yaml' "$candidate"; then
  db_id=$("${compose[@]}" ps -q db)
  if [[ -n "$db_id" ]]; then
    running_image=$(docker inspect --format '{{.Image}}' "$db_id")
    local_image=$(docker image inspect postgres:17-alpine --format '{{.Id}}')
    [[ "$running_image" == "$local_image" ]] || { echo "PostgreSQL image differs; use separate maintenance"; exit 1; }
    # The caller takes a verified backup before entering deployment.
    "${compose[@]}" up -d --pull never --wait --wait-timeout 120 db
  else
    "${compose[@]}" up -d --pull missing --wait --wait-timeout 120 db
  fi
else
  "${compose[@]}" up -d --no-recreate --pull missing --wait --wait-timeout 120 db
fi
expected_schema=$(sed -n 's/^SCHEMA_REVISION=//p' "$candidate")
[[ "$expected_schema" =~ ^[A-Za-z0-9_]+$ ]]
db_query() {
  "${compose[@]}" exec -T db psql -X -v ON_ERROR_STOP=1 -At -U zubrika -d zubrika -c "$1"
}
has_revision=$(db_query "SELECT to_regclass('public.alembic_version') IS NOT NULL")
case "$has_revision" in
  t) actual_schema=$(db_query "SELECT version_num FROM public.alembic_version") ;;
  f) actual_schema="" ;;
  *) echo "Unexpected migration table state"; exit 1 ;;
esac
if [[ "$actual_schema" != "$expected_schema" ]]; then
  if [[ -f releases/current.env ]]; then scripts/backup.sh --locked; fi
  # The migration needs DB only; do not claim the running backend static SMTP IP.
  docker compose -f compose.yaml --env-file config/.env --env-file "$candidate" run --rm --no-deps -T backend alembic upgrade head
  echo "Database migration completed."
else
  echo "Schema already at $expected_schema; pre-migration backup and migration skipped."
fi
test "$(db_query 'SELECT version_num FROM public.alembic_version')" = "$expected_schema"
"${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 180 backend frontend
expected=$(sed -n 's/^APP_VERSION=//p' "$candidate")
http_port=$(sed -n 's/^HTTP_PORT=//p' "$candidate")
http_port=${http_port:-80}
curl --fail --silent --show-error --max-time 10 "http://127.0.0.1:$http_port/health" |
  python3 -c 'import json,sys; x=json.load(sys.stdin); assert x["status"]=="ok" and x["database"]=="ok" and x["schema_revision"]==sys.argv[2] and x["version"]==sys.argv[1], x' "$expected" "$expected_schema"
curl --fail --silent --show-error --max-time 10 "http://127.0.0.1:$http_port/" | grep -F 'id="app"' >/dev/null
if [[ -f releases/current.env ]]; then cp releases/current.env releases/previous.env; fi
mv "$candidate" releases/current.env
docker compose --env-file config/.env --env-file releases/current.env ps
echo "Confirmed release: $expected"

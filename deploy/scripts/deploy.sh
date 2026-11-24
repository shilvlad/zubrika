#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/zubrika
exec 9>releases/deploy.lock
flock -w 300 9
candidate=releases/candidate.env
test -f "$candidate"
compose=(docker compose --env-file config/.env --env-file "$candidate")
"${compose[@]}" config -q
"${compose[@]}" pull
if [[ -f releases/current.env ]]; then
  scripts/backup.sh --locked
fi
# Existing release backup has completed. Keep existing backend running during additive migrations.
"${compose[@]}" up -d --wait --wait-timeout 120 db
"${compose[@]}" run --rm --no-deps backend alembic upgrade head
echo "Database migration completed."
"${compose[@]}" up -d --wait --wait-timeout 180 --remove-orphans
expected=$(sed -n 's/^APP_VERSION=//p' "$candidate")
curl --fail --silent --show-error --max-time 10 http://127.0.0.1/health |
  python3 -c 'import json,sys; x=json.load(sys.stdin); assert x["status"]=="ok" and x["database"]=="ok" and x["schema_revision"]=="0001_domain_schemas" and x["version"]==sys.argv[1], x' "$expected"
curl --fail --silent --show-error --max-time 10 http://127.0.0.1/ | grep -F 'id="app"' >/dev/null
if [[ -f releases/current.env ]]; then cp releases/current.env releases/previous.env; fi
mv "$candidate" releases/current.env
"${compose[0]}" compose --env-file config/.env --env-file releases/current.env ps
echo "Confirmed DEV release: $expected"

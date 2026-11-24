#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/zubrika
if [[ "${1:-}" != "--locked" ]]; then
  exec 9>releases/deploy.lock
  flock -w 300 9
fi
if [[ ! -f releases/current.env ]]; then
  echo "No confirmed release; backup skipped."
  exit 0
fi
compose=(docker compose --env-file config/.env --env-file releases/current.env)
stamp=$(date -u +%Y%m%dT%H%M%S)
tmp=$(mktemp backups/postgresql/.dump.XXXXXX)
trap 'rm -f "$tmp"' EXIT
"${compose[@]}" exec -T db pg_dump -U zubrika -d zubrika -Fc > "$tmp"
test -s "$tmp"
"${compose[@]}" exec -T db pg_restore -l < "$tmp" >/dev/null
mv "$tmp" "backups/postgresql/zubrika-$stamp.dump"
find backups/postgresql -maxdepth 1 -type f -name 'zubrika-*.dump' -mtime +13 -delete
echo "Backup completed: $stamp"

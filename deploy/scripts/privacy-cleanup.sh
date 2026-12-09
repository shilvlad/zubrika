#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/zubrika
exec 9>releases/deploy.lock
flock -w 300 9
test -f releases/current.env
docker compose --env-file config/.env --env-file releases/current.env exec -T backend python -m app.modules.identity.retention

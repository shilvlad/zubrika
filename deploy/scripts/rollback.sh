#!/usr/bin/env bash
# Same-schema rollback only. Never use for an incompatible database migration.
set -euo pipefail
umask 077
cd /opt/zubrika
exec 9>releases/deploy.lock
flock -w 300 9
test -f releases/current.env
test -f releases/previous.env
test ! -e releases/candidate.env
current=$(sed -n 's/^SCHEMA_REVISION=//p' releases/current.env)
previous=$(sed -n 's/^SCHEMA_REVISION=//p' releases/previous.env)
[[ "$current" =~ ^[A-Za-z0-9_]+$ && "$current" == "$previous" ]]
scripts/backup.sh --locked
cp releases/previous.env releases/candidate.env
# Inherit the same lock in deploy.sh (its own flock would deadlock).
scripts/deploy.sh --locked

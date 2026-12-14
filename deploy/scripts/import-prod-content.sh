#!/usr/bin/env bash
# Runs on an existing explicitly selected host under the deploy account. No container recreation.
set -euo pipefail
umask 077
cd /opt/zubrika
sha="${1:?expected deployed release SHA}"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
target="${2:-prod}"
[[ "$target" == prod || "$target" == dev ]]
grep -Fxq "APP_ENV=$target" config/.env
grep -Fxq "APP_VERSION=$sha" releases/current.env
exec 9>releases/deploy.lock
flock -w 300 9
grep -Fxq "APP_VERSION=$sha" releases/current.env
compose=(docker compose --env-file config/.env --env-file releases/current.env)
stage=$(mktemp -d)
container_stage=""
cleanup() {
  if [[ -n "$container_stage" ]]; then
    "${compose[@]}" exec -T backend python -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$container_stage" || true
  fi
  rm -rf "$stage"
}
trap cleanup EXIT
tar -xf - -C "$stage"
test -f "$stage/publish.py"
test -f "$stage/history/manifest.json"
test -s releases/current.env
"${compose[@]}" exec -T backend python -c 'import os,sys; assert os.environ["APP_ENV"]==sys.argv[2] and os.environ["APP_VERSION"]==sys.argv[1]' "$sha" "$target"
scripts/backup.sh --locked
container_stage=$("${compose[@]}" exec -T backend python -c 'import tempfile; print(tempfile.mkdtemp(prefix="zubrika-import-"))')
# Copy package bytes via stdin, without changing container mounts or restarting.
tar -C "$stage" -cf - history | "${compose[@]}" exec -T backend python -c 'import tarfile,sys; t=tarfile.open(fileobj=sys.stdin.buffer,mode="r|"); t.extractall(sys.argv[1],filter="data")' "$container_stage"
"${compose[@]}" exec -T -e EXPECTED_RELEASE_SHA="$sha" backend python - "$container_stage/history" < "$stage/publish.py"

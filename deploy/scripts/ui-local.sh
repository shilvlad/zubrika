#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export COMPOSE_PROJECT_NAME="zubrika-ui-$(id -u)"
export POSTGRES_PASSWORD="ui-disposable-only"
export HTTP_BIND=127.0.0.1 HTTP_PORT=18080 APP_ENV=local AUTH_LOCAL_ORIGIN=http://127.0.0.1:18080
export AUTH_DEV_TEST=false APP_VERSION=ui-local
export BACKEND_IMAGE=zubrika-backend:ui-local FRONTEND_IMAGE=zubrika-frontend:ui-local
export HOST_METRICS_DIR="${TMPDIR:-/tmp}/zubrika-ui-metrics"
mkdir -p "$HOST_METRICS_DIR"
# Never operate on the standard compose project, even if .env exists.
compose(){ docker compose --env-file /dev/null -p "$COMPOSE_PROJECT_NAME" "$@"; }
case "${1:-up}" in
 up)
   docker build -t "$BACKEND_IMAGE" backend
   docker build -t "$FRONTEND_IMAGE" frontend
   compose up -d --wait db
   compose run --rm --no-deps -T backend alembic upgrade head
   compose run --rm --no-deps -T backend python - < deploy/scripts/test_content_import.py
   compose run --rm --no-deps -T backend python - < deploy/scripts/test_assessment_fixture.py
   compose up -d --wait
   ;;
 down) compose down -v --remove-orphans ;;
 *) echo 'Usage: bash deploy/scripts/ui-local.sh up|down' >&2; exit 2 ;;
esac

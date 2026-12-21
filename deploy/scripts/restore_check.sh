#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ "${COMPOSE_PROJECT_NAME:-}" == zubrika-restore && "${APP_ENV:-}" == local && "${HTTP_BIND:-}" == 127.0.0.1 ]] || exit 1
exec > >(tee restore-report.txt) 2>&1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker build --target runtime -t "$BACKEND_IMAGE" backend
docker build -t "$FRONTEND_IMAGE" frontend
python3 deploy/scripts/assemble_grade7.py --acceptance --output "$work/grade7"
# Only synthetic public curriculum is mounted; dump directory stays private.
chmod -R a+rX "$work/grade7"
docker compose up -d --wait --wait-timeout 120 db
docker compose run --rm --no-deps -T backend alembic upgrade head
docker compose run --rm --no-deps -T -e APP_ENV=dev -v "$work/grade7:/grade7:ro" backend python - /grade7 < deploy/scripts/publish_grade7_dev.py
docker compose up -d --wait --wait-timeout 180
docker compose exec -T backend python - <<'PY'
from app.db import make_engine
from sqlalchemy.orm import Session
from app.modules.identity.service import register,verify_email
with Session(make_engine()) as db:
    token=register(db,"student@example.com","test-password-123","Restore smoke",7)
    db.commit()
    assert verify_email(db,token)
    db.commit()
PY
start=$(date +%s)
docker compose exec -T db pg_dump -U zubrika -d zubrika -Fc > "$work/backup.dump"
test -s "$work/backup.dump"
docker compose exec -T db pg_restore -l < "$work/backup.dump" >/dev/null
docker compose exec -T db createdb -U zubrika zubrika_restore
docker compose exec -T db pg_restore -U zubrika -d zubrika_restore --exit-on-error < "$work/backup.dump"
echo "Backup and restore elapsed seconds: $(($(date +%s)-start))"
docker compose run --rm --no-deps -T -e DB_NAME=zubrika_restore backend python - < deploy/scripts/check_schema.py
for database in zubrika zubrika_restore; do
  docker compose exec -T db psql -X -U zubrika -d "$database" -At -v ON_ERROR_STOP=1 > "$work/$database.counts" <<'SQL'
SELECT format('SELECT %L, count(*) FROM %I.%I;',schemaname||'.'||tablename,schemaname,tablename)
FROM pg_tables WHERE schemaname IN ('identity','users','content','learning','assessment','analytics','management') ORDER BY schemaname,tablename \gexec
SQL
done
diff -u "$work/zubrika.counts" "$work/zubrika_restore.counts"
docker compose run --rm --no-deps -T -e DB_NAME=zubrika_restore -v "$work/grade7:/grade7:ro" backend python - <<'PY'
from pathlib import Path
from app.modules.content.import_csv import load_bundle
from app.db import make_engine
from sqlalchemy.orm import Session
from app.modules.content.service import catalog_items
from app.modules.identity.service import login
_, data = load_bundle(Path("/grade7"))
expected = {r["external_id"] for name in ("events.csv", "terms.csv", "items.csv")
            for r in data[name] if r["status"] == "published"}
assert expected, "Empty acceptance catalogue"
with Session(make_engine()) as db:
    actual = {r["external_id"] for r in catalog_items(db,"history",7,None,None,0)}
    assert actual == expected, (len(expected), len(actual))
    assert login(db,"student@example.com","test-password-123")
    db.rollback()
print("Restored catalogue and verified user login OK")
PY
echo "Restore verification passed (synthetic data only)"

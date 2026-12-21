"""Transactional history-only publication on an existing PROD backend."""
import json
import os
import sys
from pathlib import Path
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.models import Curriculum
from app.modules.content.service import catalog_items, catalog_topics

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def main():
    require(os.environ.get("APP_ENV") == "prod", "PROD required")
    require(os.environ.get("APP_VERSION") == os.environ.get("EXPECTED_RELEASE_SHA"), "Unexpected running release")
    manifest, data = load_bundle(Path(sys.argv[1]))
    rows = [r for n in ("events.csv", "terms.csv", "items.csv") for r in data[n]]
    published = {r["external_id"] for r in rows if r["status"] == "published"}
    archived = {r["external_id"] for r in rows if r["status"] == "archived"}
    topics = {r["code"] for r in data["topics.csv"]}
    require(manifest["subject"] == "history", "History only")
    require(len(published) >= 681 and len(archived) >= 3 and len(topics) == 58, "Incomplete package")
    require(len(published | archived) == len(rows) and published.isdisjoint(archived), "Invalid package status or ID")
    require(len(data["curriculum.csv"]) == 1, "Expected one curriculum")
    curriculum = data["curriculum.csv"][0]
    require((curriculum["code"], curriculum["version"], curriculum["status"]) == ("ru-ooo", "2026-08-19", "active"), "Unexpected curriculum")
    engine = make_engine()
    try:
        with Session(engine) as db:
            db.execute(text("SET LOCAL lock_timeout='30s'"))
            db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
            active = db.scalar(select(Curriculum).where(Curriculum.status == "active", Curriculum.code == "ru-ooo"))
            require(active is not None and (active.code, active.version) == (curriculum["code"], curriculum["version"]), "Refusing curriculum switch")
            before = {r["external_id"] for r in catalog_items(db, "history", 7, None, None, 0)}
            require(before <= published | archived, "Unexpected existing visible IDs; refusing to overwrite or detach")
            counts = apply(db, manifest, data, True)
            visible = {r["external_id"] for r in catalog_items(db, "history", 7, None, None, 0)}
            visible_topics = {r["code"] for r in catalog_topics(db, "history", 7)["topics"]}
            require(visible == published, f"Catalog mismatch: missing={len(published-visible)}, extra={len(visible-published)}")
            require(topics <= visible_topics, "Missing topics")
            require(archived.isdisjoint(visible), "Archived materials visible")
            db.commit()
            print(json.dumps({"before": len(before), "published": len(visible), "archived": len(archived), "topics": len(visible_topics), "counts": counts}, ensure_ascii=False))
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()

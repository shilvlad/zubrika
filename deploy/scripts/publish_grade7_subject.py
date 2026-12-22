"""Publish one approved grade 7 subject, preserving existing IDs and revisions."""
import json
import os
import sys
from pathlib import Path
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.grade7_practice import install_practice
from app.modules.content.models import Curriculum, Subject
from app.modules.content.knowledge import items
from app.modules.content.service import catalog_items, catalog_topics

EXPECTED = {"geography": (293, 30), "physics": (272, 26), "mathematics": (550, 31), "russian": (350, 21)}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def main():
    require(os.environ.get("APP_ENV") in {"dev", "prod", "local"}, "Unexpected environment")
    require(os.environ.get("EXPECTED_RELEASE_SHA") and os.environ.get("APP_VERSION") == os.environ.get("EXPECTED_RELEASE_SHA"), "Unexpected running release")
    manifest, data = load_bundle(Path(sys.argv[1]))
    subject = manifest["subject"]
    require(subject in EXPECTED, "Unsupported subject")
    expected_rows, expected_topics = EXPECTED[subject]
    rows = data["terms.csv"]
    ids = {r["external_id"] for r in rows}
    topics = {r["code"] for r in data["topics.csv"]}
    require(len(rows) == len(ids) == expected_rows and len(topics) == expected_topics, "Incomplete subject package")
    require(not data["events.csv"] and not data["items.csv"], "Unexpected material types")
    prefix = f"g7-{subject}-"
    require(all(i.startswith(prefix) for i in ids) and all(t.startswith(prefix) for t in topics), "Unexpected IDs")
    require(all(r["status"] == "draft" for r in rows + data["topics.csv"]), "Expected editorial drafts")
    require(len(data["curriculum.csv"]) == 1, "Expected curriculum")
    c = data["curriculum.csv"][0]
    require((c["code"], c["version"]) == ("ru-ooo", "2026-08-19"), "Unexpected curriculum")
    for key in ("item_grades.csv", "topic_grades.csv"):
        require(all((r["grade"], r["curriculum_code"], r["curriculum_version"]) == ("7", c["code"], c["version"]) for r in data[key]), "Wrong grade")
    require({r["external_id"] for r in data["item_grades.csv"]} == ids, "Missing grade")
    require({r["external_id"] for r in data["item_topics.csv"]} == ids and all(r["topic_code"] in topics for r in data["item_topics.csv"]), "Invalid topic links")
    require({r["external_id"] for r in data["item_sources.csv"]} == ids, "Missing source")
    require({r["topic_code"] for r in data["topic_grades.csv"]} == topics, "Missing topic grade")
    data["curriculum.csv"] = []
    for r in rows + data["topics.csv"]:
        r["status"] = "published"
    engine = make_engine()
    try:
        with Session(engine) as db:
            db.execute(text("SET LOCAL lock_timeout='30s'"))
            db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
            active = db.scalar(select(Curriculum).where(Curriculum.status == "active", Curriculum.code == "ru-ooo"))
            require(active and (active.code, active.version) == (c["code"], c["version"]), "Refusing curriculum change")
            require(db.scalar(select(Subject).where(Subject.code == subject, Subject.status == "published")), "Subject unavailable")
            before = {r["external_id"]: (r["id"], r["revision"], r["status"]) for r in db.execute(select(items)).mappings()}
            visible_before = {r["external_id"] for r in catalog_items(db, subject, 7, None, None, 0)}
            counts = apply(db, manifest, data, True)
            install_practice(db, Path(sys.argv[1]), subject, rows)
            after = {r["external_id"]: (r["id"], r["revision"], r["status"]) for r in db.execute(select(items)).mappings()}
            require(all(after.get(k) == v for k, v in before.items() if k not in ids or v[2] == "published"), "Existing published or unrelated material changed")
            visible = {r["external_id"] for r in catalog_items(db, subject, 7, None, None, 0)}
            visible_topics = {r["code"] for r in catalog_topics(db, subject, 7)["topics"]}
            require(ids <= visible and visible_before <= visible and topics <= visible_topics, "Catalog verification failed")
            db.commit()
            print(json.dumps({"subject": subject, "before": len(visible_before), "package": len(ids), "visible": len(visible), "topics": len(visible_topics), "counts": counts}, ensure_ascii=False))
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()

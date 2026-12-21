"""Publish acceptance content to DEV, preserving all user data."""
import os, sys, json
from pathlib import Path
from sqlalchemy import select, delete, text
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.scope import BASIC_SCOPE
from app.modules.content.models import Curriculum, Topic, TopicCurriculum, Subject
from app.modules.content.service import catalog_items, catalog_topics

if os.environ.get("APP_ENV") != "dev":
    raise SystemExit("DEV environment required")
manifest, data = load_bundle(Path(sys.argv[1]))
material_rows = [r for n in ("events.csv","terms.csv","items.csv") for r in data[n]]
expected = {r["external_id"] for r in material_rows if r["status"] == "published"}
archived = {r["external_id"] for r in material_rows if r["status"] == "archived"}
codes = {r["code"] for r in data["topics.csv"]}
# Preserve the accepted baseline; additions do not require a code change.
# The assembler checks unique IDs, all links and explicit duplicate retirement.
assert manifest["subject"] == "history" and len(material_rows) >= 684 and len(expected) >= 681 and len(archived) >= 3 and len(codes) == 58
assert len(expected | archived) == len(material_rows) and expected.isdisjoint(archived)
assert len(data["curriculum.csv"]) == 1
c = data["curriculum.csv"][0]
engine = make_engine()
try:
    with Session(engine) as db:
        db.execute(text("SET LOCAL lock_timeout='30s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
        active = db.scalar(select(Curriculum).where(Curriculum.status == "active", Curriculum.code == "ru-ooo"))
        if active and (active.code, active.version) != (c["code"], c["version"]):
            raise RuntimeError("Unexpected active curriculum; no global switch")
        counts = apply(db, manifest, data, True)
        curriculum = db.scalar(select(Curriculum).where(Curriculum.code == c["code"], Curriculum.version == c["version"]))
        subject = db.scalar(select(Subject).where(Subject.code == "history"))
        old = list(db.scalars(select(Topic.id).join(TopicCurriculum, TopicCurriculum.topic_id == Topic.id)
            .where(Topic.subject_id == subject.id, TopicCurriculum.curriculum_id == curriculum.id,
                   TopicCurriculum.grade_id == 7, Topic.code.not_in(codes))))
        detached = 0
        if old:
            detached = db.execute(delete(TopicCurriculum).where(TopicCurriculum.topic_id.in_(old),
                TopicCurriculum.scope_code==BASIC_SCOPE,
                TopicCurriculum.curriculum_id == curriculum.id, TopicCurriculum.grade_id == 7)).rowcount
        visible = {r["external_id"] for r in catalog_items(db,"history",7,None,None,0)}
        visible_topics = {r["code"] for r in catalog_topics(db,"history",7)["topics"]}
        if visible != expected or visible_topics != codes:
            raise RuntimeError(f"Catalog verification failed: missing={len(expected-visible)}, extra={len(visible-expected)}, topic mismatch={len(visible_topics ^ codes)}")
        db.commit()
        print(json.dumps({"published":len(visible),"archived":len(archived),"topics":len(visible_topics),"legacy_topic_links_detached":detached,"counts":counts},ensure_ascii=False))
finally:
    engine.dispose()

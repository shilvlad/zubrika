"""Run inside exact CI backend image against disposable PostgreSQL only."""
import tempfile
from pathlib import Path
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply, ImportFailure
from app.modules.content.knowledge import items, revisions

engine=make_engine()
with tempfile.TemporaryDirectory() as temp:
    p=Path(temp)
    files={
        "manifest.json":'{"schema_version":1,"subject":"history","language":"ru","change_reason":"CI synthetic fixture"}',
        "curriculum.csv":"code,version,name,source_url,status\nci,1,Test curriculum,https://example.com/curriculum,active\n",
        "topics.csv":"code,parent_code,name,description,sort_order,status\nci-root,,Root,,0,published\nci-child,ci-root,Child,,1,published\n",
        "topic_grades.csv":"topic_code,curriculum_code,curriculum_version,grade\nci-child,ci,1,7\n",
        "sources.csv":"external_id,title,author,publisher,url,publication_year,source_type,license\nci-source,Test source,,,https://example.com/source,,test,\n",
        "events.csv":"external_id,title,year,description,difficulty,status\nci-event,Test event,-44,Test description,1,published\n",
        "item_grades.csv":"external_id,curriculum_code,curriculum_version,grade\nci-event,ci,1,7\n",
        "item_topics.csv":"external_id,topic_code\nci-event,ci-child\n",
        "item_sources.csv":"external_id,source_external_id,locator\nci-event,ci-source,Page 1\n"}
    for name,content in files.items():
        (p/name).write_text(content,encoding="utf-8")
    manifest,data=load_bundle(p)
    with Session(engine) as db:
        try:
            apply(db,manifest,data)
            raise AssertionError("Publication must require explicit permission")
        except ImportFailure:
            db.rollback()
        apply(db,manifest,data,True)
        db.rollback()
        assert db.scalar(select(func.count()).select_from(items))==0
        apply(db,manifest,data,True)
        db.commit()
        first=db.execute(select(items)).mappings().one()
        apply(db,manifest,data,True)
        db.commit()
        second=db.execute(select(items)).mappings().one()
        assert first["id"]==second["id"] and second["revision"]==1
        assert db.scalar(select(func.count()).select_from(revisions))==1
        data["events.csv"][0]["year"]="0"
        try:
            apply(db,manifest,data,True)
            raise AssertionError("Year zero must fail")
        except ImportFailure:
            db.rollback()
        data["events.csv"][0]["year"]="1517"
        apply(db,manifest,data,True)
        db.commit()
        current=db.execute(select(items)).mappings().one()
        assert current["id"]==first["id"] and current["revision"]==2 and current["semantic_revision"]==2
        assert db.scalar(select(func.count()).select_from(revisions))==2
        # Roll back the fixture by deleting it through a separate disposable database cleanup at CI teardown.
        # Leave fixture for API test.
print("CSV import verified: rollback, publish gate, stable ID, revisions, idempotency, no year zero")

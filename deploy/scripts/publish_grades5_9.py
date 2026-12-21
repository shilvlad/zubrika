"""Publish the explicitly authorized starter bundles atomically; preserve existing curriculum and records."""
import os
import sys
import json
from pathlib import Path
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.models import Curriculum, Subject
from app.modules.content.knowledge import items
from app.modules.content.service import catalog_items, catalog_topics

expected = {"5-history":29,"6-history":35,"8-history":33,"9-history":33,"5-mathematics":16,"6-mathematics":16,"8-mathematics":16,"9-mathematics":16,"5-russian":16,"6-russian":16,"8-russian":16,"9-russian":16,"5-geography":16,"6-geography":16,"8-geography":16,"9-geography":16,"8-physics":18,"9-physics":18}
if os.environ.get("APP_ENV") not in {"prod","local"}:
    raise SystemExit("Require PROD or isolated local test")
root = Path(sys.argv[1])
engine = make_engine()
with Session(engine) as db:
    db.execute(text("SET LOCAL lock_timeout='30s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    active = db.scalar(select(Curriculum).where(Curriculum.status=="active", Curriculum.code=="ru-ooo"))
    assert active and (active.code,active.version)==("ru-ooo","2026-08-19"), "Unexpected active curriculum"
    before = {r["external_id"]: (r["id"],r["revision"],r["status"]) for r in db.execute(select(items)).mappings()}
    imported = set()
    report = {}
    for key,count in expected.items():
        grade,subject = key.split("-",1)
        grade = int(grade)
        manifest,data = load_bundle(root/subject/("grade"+str(grade)))
        assert manifest["subject"]==subject
        assert db.scalar(select(Subject).where(Subject.code==subject,Subject.status=="published"))
        assert len(data["curriculum.csv"])==1
        c=data["curriculum.csv"][0]
        assert (c["code"],c["version"])==(active.code,active.version)
        data["curriculum.csv"]=[]
        ids={r["external_id"] for k in ("terms.csv","events.csv","items.csv") for r in data[k]}
        assert len(ids)==count and not (ids & imported)
        assert all(i.startswith(f"g{grade}-{subject}-") for i in ids)
        assert all(int(r["grade"])==grade and (r["curriculum_code"],r["curriculum_version"])==(active.code,active.version) for k in ("item_grades.csv","topic_grades.csv") for r in data[k])
        # Do not silently overwrite an existing item or topic; reimport of identical data is allowed.
        for k in ("terms.csv","events.csv","items.csv","topics.csv"):
            for r in data[k]:
                assert r["status"]=="draft"
                r["status"]="published"
        counts=apply(db,manifest,data,True)
        visible={r["external_id"] for r in catalog_items(db,subject,grade,None,None,0)}
        assert ids<=visible, (key,len(ids-visible))
        visible_topics={r["code"] for r in catalog_topics(db,subject,grade)["topics"]}
        assert {r["code"] for r in data["topics.csv"]}<=visible_topics
        imported.update(ids)
        report[key]={"published":len(ids),"visible":len(visible),"counts":counts}
    after={r["external_id"]:(r["id"],r["revision"],r["status"]) for r in db.execute(select(items)).mappings()}
    assert all(after[k]==v for k,v in before.items() if k not in imported), "Existing unrelated records changed"
    assert all(after[k]==v for k,v in before.items() if k in imported and v[2]=="published"), "Existing published records changed; use editorial revision"
    assert len(imported)==358
    db.commit()
    print(json.dumps(report,ensure_ascii=False))
engine.dispose()

"""Atomic additive grade 7 pilot publication; only use in explicitly authorized environments."""
import os, sys, json
from pathlib import Path
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.grade7_practice import install_practice
from app.modules.content.models import Curriculum, Subject
from app.modules.content.service import catalog_items, catalog_topics

EXPECTED = {"history": (684,"История"), "russian": (350,"Русский язык"), "mathematics": (550,"Математика"), "physics": (272,"Физика"), "geography": (293,"География")}
if os.environ.get("APP_ENV") not in {"prod","local"}:
    raise SystemExit("Require PROD or isolated local test")
root = Path(sys.argv[1])
engine = make_engine()
with Session(engine) as db:
    db.execute(text("SET LOCAL lock_timeout='30s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    active = db.scalar(select(Curriculum).where(Curriculum.status=="active", Curriculum.code=="ru-ooo"))
    if active and (active.code,active.version)!=("ru-ooo","2026-08-19"):
        raise RuntimeError("Unexpected active curriculum; refusing global switch")
    report={}
    for i,(code,(expected,name)) in enumerate(EXPECTED.items(),1):
        manifest,data=load_bundle(root/code)
        assert manifest["subject"]==code
        ids={r["external_id"] for k in ("events.csv","terms.csv","items.csv") for r in data[k]}
        assert len(ids)>=expected if code=="history" else len(ids)==expected
        archived={r["external_id"] for k in ("events.csv","terms.csv","items.csv") for r in data[k] if r["status"]=="archived"}
        assert len(archived)>=3 and len(ids-archived)>=681 if code=="history" else not archived
        active_ids=ids-archived
        assert len(data["curriculum.csv"])==1
        c=data["curriculum.csv"][0]
        assert (c["code"],c["version"])==("ru-ooo","2026-08-19")
        c["status"]="active"
        for k in ("topics.csv","events.csv","terms.csv","items.csv"):
            for r in data[k]:
                if k=="topics.csv" or r["status"]!="archived":
                    r["status"]="published"
        subject=db.scalar(select(Subject).where(Subject.code==code))
        if subject is None:
            db.add(Subject(code=code,name=name,description="Учебные материалы 7 класса",status="published",sort_order=i*10))
        else:
            subject.status="published"
        db.flush()
        counts=apply(db,manifest,data,True)
        install_practice(db, root / code, code, data["terms.csv"])
        visible={r["external_id"] for r in catalog_items(db,code,7,None,None,0)}
        assert active_ids<=visible, (code,len(active_ids-visible))
        assert archived.isdisjoint(visible), (code,"archived items are visible")
        visible_topics={r["code"] for r in catalog_topics(db,code,7)["topics"]}
        assert {r["code"] for r in data["topics.csv"]}<=visible_topics
        report[code]={"published":len(active_ids),"archived":len(archived),"visible":len(visible),"counts":dict(counts)}
    db.commit()
    print(json.dumps(report,ensure_ascii=False))
engine.dispose()

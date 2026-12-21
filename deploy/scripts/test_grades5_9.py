"""Validate starter packages on an isolated DB without altering existing content."""
from pathlib import Path
import sys
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.content.import_csv import load_bundle, apply
from app.modules.content.models import Subject, Curriculum
from app.modules.content.knowledge import items

root = Path(sys.argv[1])
expected = {"5-history":29,"6-history":35,"8-history":33,"9-history":33,"5-mathematics":16,"6-mathematics":16,"8-mathematics":16,"9-mathematics":16,"5-russian":16,"6-russian":16,"8-russian":16,"9-russian":16,"5-geography":16,"6-geography":16,"8-geography":16,"9-geography":16,"8-physics":18,"9-physics":18}
names = {"history":"История","mathematics":"Математика","russian":"Русский язык","geography":"География","physics":"Физика"}
engine = make_engine()
with Session(engine) as db:
    before = {r["external_id"]: (r["id"],r["revision"]) for r in db.execute(select(items)).mappings()}
    active = db.scalar(select(Curriculum).where(Curriculum.status=="active", Curriculum.code=="ru-ooo"))
    assert not active or (active.code,active.version)==("ru-ooo","2026-08-19")
    for key,count in expected.items():
        grade,subject = key.split("-",1)
        manifest,data = load_bundle(root/subject/("grade"+grade))
        assert manifest["subject"]==subject
        assert sum(len(data[k]) for k in ("terms.csv","events.csv","items.csv"))==count
        assert all(r["status"]=="draft" for k in ("terms.csv","events.csv","items.csv","topics.csv") for r in data[k])
        # Do not overwrite or demote the existing active curriculum.
        if active:
            data["curriculum.csv"]=[]
        if not db.scalar(select(Subject).where(Subject.code==subject)):
            db.add(Subject(code=subject,name=names[subject],status="published"))
            db.flush()
        apply(db,manifest,data,False)
        print(key,count)
    after = {r["external_id"]: (r["id"],r["revision"]) for r in db.execute(select(items)).mappings()}
    assert all(after[k]==v for k,v in before.items())
    assert len(after)-len(before)==sum(expected.values())
    db.rollback()
print("Starter bundle import validation passed")
engine.dispose()

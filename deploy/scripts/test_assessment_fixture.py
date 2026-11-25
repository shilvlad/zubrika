"""Extend disposable CI fixture only, after identity/import tests."""
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.db import make_engine
from app.modules.content.knowledge import items,types,item_grades,item_topics,item_sources
from uuid import uuid4
from datetime import UTC,datetime
engine=make_engine()
with Session(engine) as db:
    base=db.execute(select(items).where(items.c.external_id=="ci-event")).mappings().one()
    for i in range(12):
        uid=uuid4()
        values=dict(base)
        values.update(id=uid,external_id=f"ci-assessment-{i}",title=f"CI Event {i}",description=f"CI Explanation {i}",attributes={"year":1600+i//2},revision=1,semantic_revision=1)
        db.execute(items.insert().values(**values))
        for table in (item_grades,item_topics,item_sources):
            for link in db.execute(select(table).where(table.c.knowledge_item_id==base["id"])).mappings():
                db.execute(table.insert().values(**{**dict(link),"knowledge_item_id":uid}))
    db.commit()

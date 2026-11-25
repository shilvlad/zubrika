"""Personal exclusion markers; no mutation of shared knowledge or history."""
from uuid import UUID
from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import select,delete,text,func
from sqlalchemy.dialects.postgresql import insert
from app.modules.users.models import excluded_items
from app.modules.users.service import get_profile
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.knowledge import items

router=APIRouter(prefix="/api/v1/users",dependencies=[Depends(local_enabled)])

def excluded_ids(db,uid):
    return set(db.scalars(select(excluded_items.c.knowledge_item_id).where(excluded_items.c.account_id==uid)))

def filter_excluded(db,uid,rows):
    if uid is None or not get_profile(db,uid)[1].honor_exclusions:
        return rows
    hidden=excluded_ids(db,uid)
    return [r for r in rows if r["id"] not in hidden]

class Mark(BaseModel):
    excluded:Annotated[bool,Field(strict=True)]

@router.get("/exclusions")
def listing(request:Request,response:Response,search:Annotated[str,Query(max_length=100)]="",offset:Annotated[int,Query(ge=0)]=0,db=Depends(database)):
    uid=require_account(request,db).id
    q=select(items.c.id,items.c.title,items.c.description,items.c.status).select_from(excluded_items.join(items,items.c.id==excluded_items.c.knowledge_item_id)).where(excluded_items.c.account_id==uid)
    if search.strip():
        q=q.where(items.c.title.icontains(search.strip(),autoescape=True))
    total=db.scalar(select(func.count()).select_from(q.subquery()))
    rows=db.execute(q.order_by(items.c.title,items.c.id).offset(offset).limit(50)).mappings()
    response.headers["Cache-Control"]="no-store"
    return {"total":total,"items":[dict(r) for r in rows]}

@router.put("/exclusions/{iid}")
def mark(iid:UUID,data:Mark,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    keys={"account_id":uid,"knowledge_item_id":iid}
    if data.excluded:
        db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
        if db.scalar(select(items.c.id).where(items.c.id==iid,items.c.status=="published")) is None:
            raise HTTPException(404,"Material unavailable")
        db.execute(insert(excluded_items).values(**keys).on_conflict_do_nothing())
    else:
        db.execute(delete(excluded_items).filter_by(**keys))
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return {"knowledge_item_id":str(iid),"excluded":data.excluded}

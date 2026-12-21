"""Owner-scoped collections and school preparation plans."""
from datetime import date,datetime,UTC
from zoneinfo import ZoneInfo
from uuid import UUID,uuid4
from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import Table,Column,Uuid,String,SmallInteger,Date,ForeignKey,select,insert,update,delete,text
from sqlalchemy.dialects.postgresql import JSONB
from app.db import Base
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.scope import BASIC_SCOPE,SCOPE_LENGTH
from app.modules.content.service import catalog_items,catalog_topics
from app.modules.users.service import get_profile
from app.modules.learning.models import progress
router=APIRouter(prefix="/api/v1/users",dependencies=[Depends(local_enabled)])
collections=Table("collections",Base.metadata,Column("id",Uuid,primary_key=True),Column("owner_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),Column("name",String(120),nullable=False),Column("item_ids",JSONB,nullable=False),schema="users")
plans=Table("preparation_plans",Base.metadata,Column("id",Uuid,primary_key=True),Column("owner_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),Column("name",String(120),nullable=False),Column("subject",String(64),nullable=False),Column("grade",SmallInteger,nullable=False),Column("topics",JSONB,nullable=False),Column("exam_date",Date,nullable=False),schema="users")
class Collection(BaseModel):
    name:Annotated[str,Field(min_length=1,max_length=120)]
    item_ids:Annotated[list[UUID],Field(max_length=500)]=[]
class Plan(BaseModel):
    name:Annotated[str,Field(min_length=1,max_length=120)]
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    topics:Annotated[list[str],Field(min_length=1,max_length=30)]
    exam_date:date
class Reset(BaseModel):
    subject:str
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    scope:Annotated[str,Field(max_length=SCOPE_LENGTH)]=BASIC_SCOPE
    topic:Annotated[str,Field(min_length=1,max_length=96)]
    confirm:bool=False
def owner(db,table,uid,iid):
    r=db.execute(select(table).where(table.c.id==iid,table.c.owner_id==uid)).mappings().one_or_none()
    if not r:raise HTTPException(404,"Not found")
    return dict(r)
def collection_ids(db,uid,iid):return set(owner(db,collections,uid,iid)["item_ids"])
def cache(response):response.headers["Cache-Control"]="no-store"
def lock(db):db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
def save(db,table,uid,iid,values):
    if not values["name"].strip():raise HTTPException(422,"Name required")
    if iid:
        owner(db,table,uid,iid);db.execute(update(table).where(table.c.id==iid).values(**values))
    else:
        if len(list(db.scalars(select(table.c.id).where(table.c.owner_id==uid).limit(100))))>=100:raise HTTPException(409,"Limit reached")
        iid=uuid4();db.execute(insert(table).values(id=iid,owner_id=uid,**values))
    db.commit();return {"id":iid}
@router.get("/collections")
def list_collections(request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;cache(response)
    return [dict(r) for r in db.execute(select(collections.c.id,collections.c.name,collections.c.item_ids).where(collections.c.owner_id==uid).order_by(collections.c.name)).mappings()]
@router.post("/collections")
def add_collection(data:Collection,request:Request,response:Response,db=Depends(database)):
    return write_collection(None,data,request,response,db)
@router.put("/collections/{iid}")
def edit_collection(iid:UUID,data:Collection,request:Request,response:Response,db=Depends(database)):
    return write_collection(iid,data,request,response,db)
def write_collection(iid,data,request,response,db):
    from app.modules.content.knowledge import items
    uid=require_account(request,db).id;lock(db);cache(response)
    ids=set(data.item_ids)
    valid=set(db.scalars(select(items.c.id).where(items.c.id.in_(ids),items.c.status=="published",items.c.quarantined.is_(False))))
    if valid!=ids:raise HTTPException(422,"Unavailable material")
    return save(db,collections,uid,iid,{"name":data.name.strip(),"item_ids":sorted(map(str,ids))})
@router.delete("/collections/{iid}")
def remove_collection(iid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,collections,uid,iid)
    db.execute(delete(collections).where(collections.c.id==iid));db.commit();cache(response);return {"deleted":True}
@router.get("/plans")
def list_plans(request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;cache(response)
    return [dict(r) for r in db.execute(select(plans.c.id,plans.c.name,plans.c.subject,plans.c.grade,plans.c.topics,plans.c.exam_date).where(plans.c.owner_id==uid).order_by(plans.c.exam_date)).mappings()]
@router.post("/plans")
def add_plan(data:Plan,request:Request,response:Response,db=Depends(database)):
    return write_plan(None,data,request,response,db)
@router.put("/plans/{iid}")
def edit_plan(iid:UUID,data:Plan,request:Request,response:Response,db=Depends(database)):
    return write_plan(iid,data,request,response,db)
def write_plan(iid,data,request,response,db):
    uid=require_account(request,db).id;lock(db);cache(response)
    cat=catalog_topics(db,data.subject,data.grade)
    if not cat or set(data.topics)-{t["code"] for t in cat["topics"]}:raise HTTPException(422,"Unknown topics")
    today=datetime.now(ZoneInfo(get_profile(db,uid)[1].timezone)).date()
    if data.exam_date<today:raise HTTPException(422,"Date is in the past")
    return save(db,plans,uid,iid,{**data.model_dump(),"topics":sorted(set(data.topics))})
@router.delete("/plans/{iid}")
def remove_plan(iid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,plans,uid,iid)
    db.execute(delete(plans).where(plans.c.id==iid));db.commit();cache(response);return {"deleted":True}
@router.get("/plans/{iid}/summary")
def plan_summary(iid:UUID,request:Request,response:Response,db=Depends(database)):
    from app.modules.learning.api import queue_data
    from app.modules.assessment.api import multi_pool
    from app.modules.assessment.generator import generate
    uid=require_account(request,db).id;p=owner(db,plans,uid,iid);cache(response)
    targets,whole=multi_pool(db,uid,p["subject"],p["grade"],None,p["topics"])
    ids={str(r["id"]) for r in targets};now=datetime.now(UTC)
    rows,*_=queue_data(db,uid,p["subject"],p["grade"],None,now)
    selected=[r for r in rows if r["knowledge_item_id"] in ids]
    pending=sum(r["category"] in {"new","changed","error","due","overdue","later_today"} for r in selected)
    days=max(1,(p["exam_date"]-now.astimezone(ZoneInfo(get_profile(db,uid)[1].timezone)).date()).days+1)
    return {"materials":len(ids),"pending":pending,"days":days,"daily_target":(pending+days-1)//days,"exam_ready":len(generate(targets,whole,limit=10,kind="all"))==10}
@router.post("/progress/reset")
def reset_progress(data:Reset,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    if not data.confirm:raise HTTPException(422,"Confirmation required")
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":f"learning:{uid}"});lock(db)
    catalog=catalog_topics(db,data.subject,data.grade,scope=data.scope)
    if not catalog or data.topic not in {t["code"] for t in catalog["topics"]}:raise HTTPException(404,"Topic not found")
    rows=catalog_items(db,data.subject,data.grade,data.topic,None,0,internal=True,catalog=catalog,scope=data.scope) or []
    ids=[r["id"] for r in rows]
    result=db.execute(delete(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id.in_(ids)))
    db.commit();cache(response);return {"reset":result.rowcount,"history_preserved":True}

@router.post("/plans/{iid}/exam")
def start_plan_exam(iid:UUID,request:Request,response:Response,db=Depends(database)):
    from app.modules.assessment.api import Start,start
    uid=require_account(request,db).id
    p=owner(db,plans,uid,iid)
    return start(Start(mode="exam",subject=p["subject"],grade=p["grade"],topics=p["topics"],kind="all",require_matching=True),request,response,db)

class CollectionMember(BaseModel):
    knowledge_item_id:UUID
    included:bool
@router.put("/collections/{iid}/member")
def collection_member(iid:UUID,data:CollectionMember,request:Request,response:Response,db=Depends(database)):
    from app.modules.content.knowledge import items
    uid=require_account(request,db).id;lock(db);cache(response)
    c=owner(db,collections,uid,iid);ids=set(c["item_ids"]);key=str(data.knowledge_item_id)
    if data.included:
        if not db.scalar(select(items.c.id).where(items.c.id==data.knowledge_item_id,items.c.status=="published",items.c.quarantined.is_(False))):raise HTTPException(404,"Material unavailable")
        ids.add(key)
        if len(ids)>500:raise HTTPException(409,"Collection limit")
    else:ids.discard(key)
    db.execute(update(collections).where(collections.c.id==iid).values(item_ids=sorted(ids)));db.commit();return {"id":iid,"item_ids":sorted(ids)}

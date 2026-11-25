"""Bounded official material editor, shared revision/import validation."""
from uuid import UUID,uuid4
from typing import Annotated,Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from pydantic import BaseModel,Field
from sqlalchemy import select,text,update,func
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.identity.roles import has_permission,log_action
from app.modules.content.models import Subject,Curriculum,Topic
from app.modules.content.knowledge import items,types,item_topics,item_grades,item_sources,sources,TYPE_NAMES
from app.modules.content.import_csv import apply,HEADERS,ImportFailure
router=APIRouter(prefix="/api/v1/admin/content",dependencies=[Depends(local_enabled)])
class Edit(BaseModel):
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    kind:Literal["event","term","person","phenomenon","period","document","organization","cause_consequence","geography"]
    title:Annotated[str,Field(min_length=1,max_length=240)]
    description:Annotated[str,Field(min_length=1,max_length=10000)]
    year:Annotated[int|None,Field(ge=-9999,le=9999,strict=True)]=None
    difficulty:Annotated[int,Field(ge=1,le=5,strict=True)]=1
    status:Literal["draft","published","archived"]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    topic:Annotated[str,Field(min_length=1,max_length=96)]
    source:Annotated[str,Field(min_length=1,max_length=128)]
    locator:Annotated[str,Field(min_length=1,max_length=500)]
    reason:Annotated[str,Field(min_length=1,max_length=500)]
    revision:Annotated[int,Field(ge=0,strict=True)]=0
class Quarantine(BaseModel):
    quarantined:bool
    reason:Annotated[str,Field(min_length=1,max_length=500)]
def actor(request,db,permission="content.publish",write=False):
    a=require_account(request,db)
    if write:db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    if not has_permission(db,a.id,permission):raise HTTPException(403,"Content permission required")
    return a
def cache(response):response.headers["Cache-Control"]="no-store"
def query():
    return select(items,types.c.code.label("kind"),Subject.code.label("subject")).join(types,items.c.type_id==types.c.id).join(Subject,items.c.subject_id==Subject.id)
@router.get("/items")
def listing(request:Request,response:Response,search:Annotated[str,Query(max_length=120)]="",offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    actor(request,db);cache(response)
    q=query()
    if search.strip():q=q.where(items.c.title.icontains(search.strip(),autoescape=True)|items.c.external_id.icontains(search.strip(),autoescape=True))
    return [dict(r) for r in db.execute(q.order_by(items.c.title,items.c.id).offset(offset).limit(50)).mappings()]
@router.get("/references")
def refs(request:Request,response:Response,subject:str="history",db=Depends(database)):
    actor(request,db);cache(response)
    topics=list(db.execute(select(Topic.code,Topic.name).join(Subject,Subject.id==Topic.subject_id).where(Subject.code==subject,Topic.status=="published").order_by(Topic.sort_order,Topic.code)).mappings())
    refs=list(db.execute(select(sources.c.external_id,sources.c.title).order_by(sources.c.title).limit(1000)).mappings())
    return {"topics":[dict(r) for r in topics],"sources":[dict(r) for r in refs]}
@router.get("/items/{iid}")
def detail(iid:UUID,request:Request,response:Response,db=Depends(database)):
    actor(request,db);cache(response)
    r=db.execute(query().where(items.c.id==iid)).mappings().one_or_none()
    if not r:raise HTTPException(404,"Material not found")
    out=dict(r)
    out["topics"]=list(db.scalars(select(Topic.code).join(item_topics,Topic.id==item_topics.c.topic_id).where(item_topics.c.knowledge_item_id==iid)))
    out["grades"]=list(db.scalars(select(item_grades.c.grade_id).join(Curriculum,Curriculum.id==item_grades.c.curriculum_id).where(item_grades.c.knowledge_item_id==iid,Curriculum.status=="active")))
    out["sources"]=[dict(x) for x in db.execute(select(sources.c.external_id,item_sources.c.locator).join(item_sources,sources.c.id==item_sources.c.source_id).where(item_sources.c.knowledge_item_id==iid)).mappings()]
    return out
@router.put("/items/{external_id}")
def save(external_id:str,data:Edit,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True)
    old=db.execute(query().where(items.c.external_id==external_id)).mappings().one_or_none()
    if (old["revision"] if old else 0)!=data.revision:raise HTTPException(409,"Material changed; reload")
    if data.year==0 or data.kind!="event" and data.year is not None:raise HTTPException(422,"Invalid year")
    if not all(x.strip() for x in (data.title,data.description,data.reason,data.locator)):raise HTTPException(422,"Empty text")
    curriculum=db.scalar(select(Curriculum).where(Curriculum.status=="active"))
    if not curriculum:raise HTTPException(409,"No active curriculum")
    bundle={k:[] for k in HEADERS}
    def add(file,**values):bundle[file].append({**{k:str(v).strip() if v is not None else "" for k,v in values.items()},"_file":file,"_line":2})
    common=dict(external_id=external_id,title=data.title,difficulty=data.difficulty,status=data.status)
    if data.kind=="event":add("events.csv",**common,year=data.year,description=data.description)
    elif data.kind=="term":add("terms.csv",**common,definition=data.description)
    else:add("items.csv",**common,type=data.kind,description=data.description)
    add("item_grades.csv",external_id=external_id,curriculum_code=curriculum.code,curriculum_version=curriculum.version,grade=data.grade)
    add("item_topics.csv",external_id=external_id,topic_code=data.topic)
    add("item_sources.csv",external_id=external_id,source_external_id=data.source,locator=data.locator)
    try:counts=apply(db,{"subject":data.subject,"change_reason":data.reason.strip()},bundle,True)
    except ImportFailure as exc:raise HTTPException(422,str(exc)) from None
    log_action(db,a.id,"content.editor.save",external_id,{"counts":counts,"reason":data.reason})
    db.commit();cache(response);return {"counts":counts}
@router.put("/items/{iid}/quarantine")
def quarantine(iid:UUID,data:Quarantine,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True)
    if not data.reason.strip():raise HTTPException(422,"Reason required")
    changed=db.execute(update(items).where(items.c.id==iid).values(quarantined=data.quarantined,updated_at=func.now()))
    if changed.rowcount!=1:raise HTTPException(404,"Material not found")
    log_action(db,a.id,"content.quarantine",iid,{"quarantined":data.quarantined,"reason":data.reason})
    db.commit();cache(response);return {"quarantined":data.quarantined}
@router.get("/quality")
def quality(request:Request,response:Response,db=Depends(database)):
    actor(request,db);cache(response)
    duplicate=db.execute(select(func.lower(func.trim(items.c.title)).label("title"),func.count().label("count")).where(items.c.status=="published").group_by(func.lower(func.trim(items.c.title))).having(func.count()>1).limit(100)).mappings()
    duplicates=[dict(r) for r in duplicate]
    missing=db.execute(select(items.c.id,items.c.title).where(items.c.status=="published",~select(item_sources.c.source_id).where(item_sources.c.knowledge_item_id==items.c.id).exists()).limit(100)).mappings()
    return {"duplicate_titles":duplicates,"missing_sources":[dict(r) for r in missing]}

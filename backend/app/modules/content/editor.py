"""Bounded official material editor, shared revision/import validation."""
from uuid import UUID,uuid4
from typing import Annotated,Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from pydantic import BaseModel,Field
from sqlalchemy import select,text,update,func,insert,delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.identity.roles import has_permission,log_action
from app.modules.content.service import active_curriculum, active_grade_link
from app.modules.content.scope import BASIC_SCOPE
from app.modules.content.models import Subject,Curriculum,Topic,TopicCurriculum,Grade
from app.modules.content.knowledge import items,types,item_topics,item_grades,item_sources,sources,TYPE_NAMES,manual,revisions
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
    out["grades"]=list(db.scalars(select(item_grades.c.grade_id).join(Curriculum,Curriculum.id==item_grades.c.curriculum_id).where(item_grades.c.knowledge_item_id==iid,active_grade_link(item_grades.c.grade_id),item_grades.c.scope_code==BASIC_SCOPE)))
    out["sources"]=[dict(x) for x in db.execute(select(sources.c.external_id,item_sources.c.locator).join(item_sources,sources.c.id==item_sources.c.source_id).where(item_sources.c.knowledge_item_id==iid)).mappings()]
    return out
@router.put("/items/{external_id}")
def save(external_id:str,data:Edit,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True)
    old=db.execute(query().where(items.c.external_id==external_id)).mappings().one_or_none()
    if (old["revision"] if old else 0)!=data.revision:raise HTTPException(409,"Material changed; reload")
    if data.year==0 or data.kind!="event" and data.year is not None:raise HTTPException(422,"Invalid year")
    if not all(x.strip() for x in (data.title,data.description,data.reason,data.locator)):raise HTTPException(422,"Empty text")
    curriculum=active_curriculum(db,data.grade)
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

class ManualCard(BaseModel):
    front:Annotated[str,Field(min_length=1,max_length=2000)]
    back:Annotated[str,Field(min_length=1,max_length=2000)]
    explanation:Annotated[str,Field(max_length=2000)]=""
class ManualQuestion(BaseModel):
    prompt:Annotated[str,Field(min_length=1,max_length=2000)]
    options:Annotated[list[str],Field(min_length=4,max_length=4)]
    correct_index:Annotated[int,Field(ge=0,le=3,strict=True)]
    explanation:Annotated[str,Field(max_length=2000)]=""
class ManualEdit(BaseModel):
    card:ManualCard|None=None
    question:ManualQuestion|None=None
    revision:Annotated[int,Field(ge=1)]
    reason:Annotated[str,Field(min_length=1,max_length=500)]
@router.get("/items/{iid}/manual")
def read_manual(iid:UUID,request:Request,response:Response,db=Depends(database)):
    actor(request,db);cache(response)
    r=db.execute(select(manual).join(items,items.c.id==manual.c.knowledge_item_id).where(manual.c.knowledge_item_id==iid,manual.c.semantic_revision==items.c.semantic_revision)).mappings().one_or_none()
    return dict(r) if r else {"card":None,"question":None}
@router.put("/items/{iid}/manual")
def save_manual(iid:UUID,data:ManualEdit,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True)
    old=db.execute(select(items).where(items.c.id==iid)).mappings().one_or_none()
    if not old:raise HTTPException(404,"Material not found")
    if old["revision"]!=data.revision:raise HTTPException(409,"Material changed")
    card=data.card.model_dump() if data.card else None
    question=data.question.model_dump() if data.question else None
    if card and (not card["front"].strip() or not card["back"].strip()):raise HTTPException(422,"Empty card")
    if question:
        question["options"]=[x.strip() for x in question["options"]]
        if not question["prompt"].strip() or any(not x or len(x)>2000 for x in question["options"]) or len({" ".join(x.casefold().split()) for x in question["options"]})!=4:raise HTTPException(422,"Four distinct options required")
    if not data.reason.strip():raise HTTPException(422,"Reason required")
    rev=old["revision"]+1;sem=old["semantic_revision"]+1
    db.execute(update(items).where(items.c.id==iid).values(revision=rev,semantic_revision=sem,updated_at=func.now()))
    vals=dict(card=card,question=question,semantic_revision=sem,updated_at=func.now())
    db.execute(pg_insert(manual).values(knowledge_item_id=iid,**vals).on_conflict_do_update(index_elements=[manual.c.knowledge_item_id],set_=vals))
    prev=db.scalar(select(revisions.c.snapshot).where(revisions.c.knowledge_item_id==iid,revisions.c.revision==old["revision"])) or {}
    db.execute(insert(revisions).values(knowledge_item_id=iid,revision=rev,semantic_revision=sem,snapshot={**prev,"manual_card":card,"manual_question":question},change_type="semantic",change_reason=data.reason))
    log_action(db,a.id,"content.manual.save",iid,{"revision":rev,"reason":data.reason})
    db.commit();cache(response);return {"revision":rev}
@router.get("/items/{iid}/revisions")
def revision_list(iid:UUID,request:Request,response:Response,offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    actor(request,db);cache(response)
    return [dict(r) for r in db.execute(select(revisions).where(revisions.c.knowledge_item_id==iid).order_by(revisions.c.revision.desc()).offset(offset).limit(30)).mappings()]
@router.get("/coverage")
def coverage(request:Request,response:Response,subject:str="history",grade:Annotated[int,Query(ge=5,le=11)]=7,db=Depends(database)):
    actor(request,db);cache(response)
    from app.modules.content.service import catalog_topics,catalog_items
    from app.modules.assessment.generator import generate
    cat=catalog_topics(db,subject,grade)
    if cat is None:raise HTTPException(404,"Subject not found")
    whole=catalog_items(db,subject,grade,None,None,0,internal=True)
    result=[]
    for t in cat["topics"]:
        rows=catalog_items(db,subject,grade,t["code"],None,0,internal=True)
        counts={}
        for r in rows:counts[r["type"]]=counts.get(r["type"],0)+1
        n=len(generate(rows,whole,limit=10,kind="all"))
        result.append({"code":t["code"],"name":t["name"],"materials":len(rows),"types":counts,"questions_up_to_10":n,"exam_ready":n==10})
    return result

class SubjectEdit(BaseModel):
    name:Annotated[str,Field(min_length=1,max_length=120)]
    description:Annotated[str,Field(max_length=2000)]=""
    status:Literal["draft","published","archived"]="draft"
    sort_order:Annotated[int,Field(ge=0,le=1000000)]=0
class TopicEdit(BaseModel):
    name:Annotated[str,Field(min_length=1,max_length=200)]
    description:Annotated[str,Field(max_length=2000)]=""
    parent_code:Annotated[str|None,Field(max_length=96)]=None
    status:Literal["draft","published","archived"]="draft"
    sort_order:Annotated[int,Field(ge=0,le=1000000)]=0
    grades:Annotated[list[int],Field(max_length=7)]=[]
def valid_code(code,limit):
    import re
    if len(code)>limit or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*",code):raise HTTPException(422,"Invalid code")
def subject_row(db,code):
    r=db.scalar(select(Subject).where(Subject.code==code))
    if not r:raise HTTPException(404,"Subject not found")
    return r
@router.get("/subjects")
def admin_subjects(request:Request,response:Response,db=Depends(database)):
    actor(request,db);cache(response)
    return [dict(r) for r in db.execute(select(Subject.__table__).order_by(Subject.sort_order,Subject.code)).mappings()]
@router.put("/subjects/{code}")
def save_subject(code:str,data:SubjectEdit,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True);valid_code(code,64)
    if not data.name.strip():raise HTTPException(422,"Name required")
    row=db.scalar(select(Subject).where(Subject.code==code))
    vals={**data.model_dump(),"name":data.name.strip()}
    if row:
        for k,v in vals.items():setattr(row,k,v)
    else:db.add(Subject(code=code,**vals))
    log_action(db,a.id,"content.subject.save",code,vals);db.commit();cache(response);return {"code":code}
@router.get("/subjects/{code}/topics")
def admin_topics(code:str,request:Request,response:Response,db=Depends(database)):
    actor(request,db);cache(response);s=subject_row(db,code)
    rows=list(db.scalars(select(Topic).where(Topic.subject_id==s.id).order_by(Topic.sort_order,Topic.code)))
    by_id={r.id:r.code for r in rows}
    grades={}
    for tid,grade in db.execute(select(TopicCurriculum.topic_id,TopicCurriculum.grade_id)
            .join(Curriculum,Curriculum.id==TopicCurriculum.curriculum_id)
            .where(TopicCurriculum.topic_id.in_(list(by_id)),active_grade_link(TopicCurriculum.grade_id),TopicCurriculum.scope_code==BASIC_SCOPE)):
        grades.setdefault(tid,[]).append(grade)
    return [{"code":r.code,"name":r.name,"description":r.description,"status":r.status,"sort_order":r.sort_order,"parent_code":by_id.get(r.parent_id),"grades":sorted(grades.get(r.id,[]))} for r in rows]
@router.put("/subjects/{code}/topics/{topic_code}")
def save_topic(code:str,topic_code:str,data:TopicEdit,request:Request,response:Response,db=Depends(database)):
    a=actor(request,db,write=True);valid_code(topic_code,96);s=subject_row(db,code)
    if not data.name.strip():raise HTTPException(422,"Name required")
    grades=set(data.grades)
    if grades-set(range(5,12)):raise HTTPException(422,"Invalid grade")
    curricula_by_grade={grade:active_curriculum(db,grade) for grade in grades}
    if any(curriculum is None for curriculum in curricula_by_grade.values()):raise HTTPException(409,"No active curriculum for selected grade")
    if grades!=set(db.scalars(select(Grade.id).where(Grade.id.in_(grades),Grade.is_active.is_(True)))):raise HTTPException(422,"Inactive grade")
    rows=list(db.scalars(select(Topic).where(Topic.subject_id==s.id)))
    by_code={r.code:r for r in rows};by_id={r.id:r for r in rows}
    current=by_code.get(topic_code);parent=by_code.get(data.parent_code)
    if data.parent_code and not parent:raise HTTPException(422,"Parent not found")
    cursor=parent;seen=set()
    while cursor:
        if cursor.code==topic_code or cursor.id in seen:raise HTTPException(422,"Topic cycle")
        seen.add(cursor.id);cursor=by_id.get(cursor.parent_id)
    if data.status=="published" and parent and parent.status!="published":raise HTTPException(422,"Parent is not published")
    vals=dict(name=data.name.strip(),description=data.description,status=data.status,sort_order=data.sort_order,parent_id=parent.id if parent else None)
    if current:
        for k,v in vals.items():setattr(current,k,v)
    else:
        current=Topic(id=uuid4(),subject_id=s.id,code=topic_code,**vals);db.add(current)
    db.flush()
    active_ids=select(Curriculum.id).where(Curriculum.status=="active")
    db.execute(delete(TopicCurriculum).where(TopicCurriculum.topic_id==current.id,TopicCurriculum.curriculum_id.in_(active_ids),TopicCurriculum.scope_code==BASIC_SCOPE))
    for grade,curriculum in sorted(curricula_by_grade.items()):
        db.add(TopicCurriculum(topic_id=current.id,curriculum_id=curriculum.id,grade_id=grade))
    log_action(db,a.id,"content.topic.save",current.id,{"subject":code,"code":topic_code,**data.model_dump()});db.commit();cache(response);return {"code":topic_code}

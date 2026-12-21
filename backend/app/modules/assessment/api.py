"""Authenticated training and exam state machines; correct answers stay server-side."""
from datetime import UTC,datetime
from app.perf import stage
from typing import Annotated,Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import select,insert,update,text,func,case
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.service import catalog_items,catalog_topics,selected_audiences
from app.modules.content.scope import BASIC_SCOPE,SCOPE_LENGTH
from app.modules.content.knowledge import item_topics
from app.modules.learning.models import progress,history
from app.modules.assessment.models import sessions,attempts
from app.modules.assessment.figures import ASSET_HEADERS,bind_figures,figure_view,figure_response
from app.modules.assessment.generator import generate,grade,public_question,matches_type,GRADE_VERSION
from app.modules.learning.api import queue_data
from app.modules.users.exclusions import filter_excluded

router=APIRouter(prefix="/api/v1/assessment",dependencies=[Depends(local_enabled)])
Mode=Literal["training","exam"]
Kind=Literal["all","event","term","person","phenomenon","period","document","organization","cause_consequence","geography"]
class Start(BaseModel):
    mode:Mode
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    topic:Annotated[str|None,Field(max_length=96)]=None
    topics:Annotated[list[str],Field(max_length=30)]=[]
    kind:Kind="event"
    errors_only:bool=False
    require_matching:bool=False
    scope:Annotated[str,Field(max_length=SCOPE_LENGTH)]=BASIC_SCOPE

class Answer(BaseModel):
    question_id:UUID
    selected_index:Annotated[int,Field(ge=0,le=3,strict=True)]
    version:Annotated[int,Field(ge=0,strict=True)]

class Advance(BaseModel):
    version:Annotated[int,Field(ge=0,strict=True)]

def lock(db,uid):
    db.execute(text("SET LOCAL lock_timeout='10s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":f"assessment:{uid}"})

def owner_row(db,uid,sid):
    row=db.execute(select(sessions).where(sessions.c.id==sid,sessions.c.user_id==uid)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404,"Session not found")
    return row

def pool(db,subject,level,topic,uid=None,*,scope=BASIC_SCOPE):
    targets=catalog_items(db,subject,level,topic,None,0,internal=True,scope=scope)
    if targets is None:
        raise HTTPException(404,"Subject not found")
    whole=targets if not topic else catalog_items(db,subject,level,None,None,0,internal=True,scope=scope)
    return filter_excluded(db,uid,targets),filter_excluded(db,uid,whole)

def multi_pool(db,uid,subject,level,topic,topics,*,scope=BASIC_SCOPE):
    if not topics:return pool(db,subject,level,topic,uid,scope=scope)
    if topic:raise HTTPException(422,"Choose single or multiple topics")
    catalog=catalog_topics(db,subject,level,scope=scope)
    if not catalog or set(topics)-{t["code"] for t in catalog["topics"]}:raise HTTPException(422,"Unknown topic")
    targets={}
    for code in set(topics):
        rows,whole=pool(db,subject,level,code,uid,scope=scope)
        targets.update((r["id"],r) for r in rows)
    return list(targets.values()),whole

def unresolved(db,uid,rows):
    latest=db.execute(select(attempts.c.knowledge_item_id,attempts.c.semantic_revision,attempts.c.correct)
        .where(attempts.c.user_id==uid).distinct(attempts.c.knowledge_item_id)
        .order_by(attempts.c.knowledge_item_id,attempts.c.answered_at.desc(),attempts.c.id.desc())).mappings()
    wrong={r["knowledge_item_id"]:r["semantic_revision"] for r in latest if not r["correct"]}
    return [r for r in rows if wrong.get(r["id"])==r["semantic_revision"]]

def feedback(question,answer):
    return {**public_question(question),"selected_index":answer,"correct_index":question["correct_index"],
            "correct":answer==question["correct_index"],"explanation":question["explanation"],
            "knowledge_item_id":question["knowledge_item_id"]}

def view(row):
    qs=row["questions"]
    answers=row["answers"]
    completed=row["status"]=="completed"
    result={"id":str(row["id"]),"mode":row["mode"],"status":row["status"],"subject":row["subject"],
        "grade":row["grade"],"topic":row["topic"],"scope":qs[0].get("curriculum_scope",BASIC_SCOPE),"topics":qs[0].get("topics",[]),"grade_version":qs[0].get("grade_version",GRADE_VERSION),"kind":qs[0].get("filter_kind","event"),"errors_only":qs[0].get("errors_only",False),"version":row["version"],"answered":len(answers),
        "total":10 if row["mode"]=="exam" else None,"question":None,"feedback":None,
        "score":row["score"] if completed and row["mode"]=="exam" else None,"result":None}
    if row["status"]=="active":
        if row["mode"]=="training":
            q=qs[-1]
            result["question"]={**public_question(q),**figure_view(row,q)}
            if q["id"] in answers:
                result["feedback"]={**feedback(q,answers[q["id"]]),**figure_view(row,q)}
        else:
            q=next((q for q in qs if q["id"] not in answers),None)
            if q:
                result["question"]={**public_question(q),**figure_view(row,q)}
    elif completed and row["mode"]=="exam":
        result["result"]=[{**feedback(q,answers[q["id"]]),**figure_view(row,q)} for q in qs]
        result["correct"]=sum(x["correct"] for x in result["result"])
    return result

def no_cache(response):
    response.headers["Cache-Control"]="no-store"

@router.get("/active")
def active(mode:Mode,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    no_cache(response)
    row=db.execute(select(sessions).where(sessions.c.user_id==uid,sessions.c.mode==mode,sessions.c.status=="active")).mappings().one_or_none()
    return view(row) if row else None

@router.get("/sessions/{sid}")
def get_session(sid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    no_cache(response)
    return view(owner_row(db,uid,sid))

@router.get("/sessions/{sid}/questions/{qid}/figure", include_in_schema=False)
def assessment_figure(sid:UUID,qid:UUID,request:Request,db=Depends(database)):
    # SameSite=Strict cookie plus browser fetch metadata and CORP. Stateless GET.
    if request.headers.get("Sec-Fetch-Site") not in {None,"same-origin","none"}:
        return Response(status_code=404,headers=ASSET_HEADERS)
    try:
        uid=require_account(request,db).id
        # Same lock order as start/advance: stabilize question eligibility and
        # current catalog publication through the bounded read transaction.
        db.execute(text("SET LOCAL lock_timeout='2s'"))
        db.execute(text("SELECT pg_advisory_xact_lock_shared(hashtextextended(:key,0))"),{"key":f"assessment:{uid}"})
        db.execute(text("SELECT pg_advisory_xact_lock_shared(73501,2)"))
        row=owner_row(db,uid,sid)
    except HTTPException as error:
        if error.status_code not in {401,404}:
            raise
        return Response(status_code=404,headers=ASSET_HEADERS)
    return figure_response(db,row,str(qid))


@router.post("/start")
def start(data:Start,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    selected_audiences(data.subject,data.grade,data.scope)
    lock(db,uid)
    no_cache(response)
    row=db.execute(select(sessions).where(sessions.c.user_id==uid,sessions.c.mode==data.mode,sessions.c.status=="active")).mappings().one_or_none()
    if row:
        # Never silently discard an active session or substitute an unrelated plan.
        if row["questions"][0].get("curriculum_scope",BASIC_SCOPE)!=data.scope or (data.require_matching and (row["subject"]!=data.subject or row["grade"]!=data.grade or row["topic"]!=data.topic or set(row["questions"][0].get("topics",[]))!=set(data.topics) or row["questions"][0].get("filter_kind","event")!=data.kind)):
            raise HTTPException(409,"Finish or abandon the active round first")
        return view(row)
    db.execute(text("SELECT pg_advisory_xact_lock_shared(73501,2)"))
    targets,whole=multi_pool(db,uid,data.subject,data.grade,data.topic,data.topics,scope=data.scope)
    if data.errors_only and data.mode!="training":
        raise HTTPException(422,"Error practice is training only")
    if data.errors_only:
        targets=unresolved(db,uid,targets)
    questions=generate(targets,whole,limit=10 if data.mode=="exam" else 1,kind=data.kind)
    for q in questions:
        q.update(filter_kind=data.kind,errors_only=data.errors_only,topics=data.topics,grade_version=GRADE_VERSION,curriculum_scope=data.scope)
    if not questions or data.mode=="exam" and len(questions)!=10:
        raise HTTPException(409,detail={"code":"insufficient_questions","available":len(questions),"required":10 if data.mode=="exam" else 1})
    bind_figures(db,questions,targets,data.subject,data.grade,data.scope)
    sid=uuid4()
    db.execute(insert(sessions).values(id=sid,user_id=uid,mode=data.mode,status="active",subject=data.subject,
        grade=data.grade,topic=data.topic,questions=questions,answers={},version=0))
    row=owner_row(db,uid,sid)
    db.commit()
    return view(row)

@router.post("/sessions/{sid}/answer")
def answer(sid:UUID,data:Answer,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    lock(db,uid)
    no_cache(response)
    row=owner_row(db,uid,sid)
    key=str(data.question_id)
    answers=dict(row["answers"])
    qs=row["questions"]
    if key in answers:
        if answers[key]!=data.selected_index:
            raise HTTPException(409,"Answer already recorded")
        return view(row)
    if row["status"]!="active" or row["version"]!=data.version:
        raise HTTPException(409,"Session changed; refresh")
    q=qs[-1] if row["mode"]=="training" else next((q for q in qs if q["id"] not in answers),None)
    if not q or q["id"]!=key:
        raise HTTPException(409,"Question changed; refresh")
    answers[key]=data.selected_index
    correct=data.selected_index==q["correct_index"]
    now=datetime.now(UTC)
    vals=dict(answers=answers,version=row["version"]+1)
    if row["mode"]=="exam" and len(answers)==10:
        vals.update(status="completed",finished_at=now,score=grade(sum(answers[x["id"]]==x["correct_index"] for x in qs),qs[0].get("grade_version","school-10-v1")))
    # Exam attempts are recorded only at completion, so statistics cannot leak interim answers.
    if row["mode"]=="training":
        record_attempt(db,row,q,data.selected_index,now)
    elif vals.get("status")=="completed":
        for question in qs:
            record_attempt(db,row,question,answers[question["id"]],now)
    db.execute(update(sessions).where(sessions.c.id==sid).values(**vals))
    new=owner_row(db,uid,sid)
    db.commit()
    return view(new)

def record_attempt(db,row,q,selected,now):
    db.execute(insert(attempts).values(id=UUID(q["id"]),session_id=row["id"],user_id=row["user_id"],
        knowledge_item_id=UUID(q["knowledge_item_id"]),semantic_revision=q["semantic_revision"],
        mode=row["mode"],subject=row["subject"],grade=row["grade"],topic=row["topic"],question=q,
        selected_index=selected,correct=selected==q["correct_index"],answered_at=now))

@router.post("/sessions/{sid}/next")
def advance(sid:UUID,data:Advance,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    lock(db,uid)
    no_cache(response)
    row=owner_row(db,uid,sid)
    if row["mode"]!="training" or row["status"]!="active":
        raise HTTPException(409,"Training not active")
    if row["version"]!=data.version:
        # Retry of advance returns existing un-answered question.
        if row["version"]==data.version+1 and row["questions"][-1]["id"] not in row["answers"]:
            return view(row)
        raise HTTPException(409,"Session changed; refresh")
    if row["questions"][-1]["id"] not in row["answers"]:
        return view(row)
    db.execute(text("SELECT pg_advisory_xact_lock_shared(73501,2)"))
    topics=row["questions"][-1].get("topics",[])
    scope=row["questions"][-1].get("curriculum_scope",BASIC_SCOPE)
    targets,whole=multi_pool(db,uid,row["subject"],row["grade"],row["topic"],topics,scope=scope)
    # Keep only the current question in the training session; history is normalized.
    recent=list(db.scalars(select(attempts.c.knowledge_item_id).where(attempts.c.session_id==sid)
        .order_by(attempts.c.answered_at.desc(),attempts.c.id).limit(20)))
    kind=row["questions"][-1].get("filter_kind","event")
    errors_only=row["questions"][-1].get("errors_only",False)
    if errors_only:
        targets=[r for r in unresolved(db,uid,targets) if matches_type(r,kind)]
        if not targets:
            db.execute(update(sessions).where(sessions.c.id==sid).values(status="completed",finished_at=datetime.now(UTC),version=row["version"]+1))
            new=owner_row(db,uid,sid)
            db.commit()
            return view(new)
    candidates=[]
    for count in (len(recent),1,0):
        candidates=generate(targets,whole,recent[:count],limit=1,kind=kind)
        if candidates:
            break
    if not candidates:
        raise HTTPException(409,detail={"code":"insufficient_questions","available":0,"required":1})
    for q in candidates:
        q.update(filter_kind=kind,errors_only=errors_only,topics=topics,grade_version=GRADE_VERSION,curriculum_scope=scope)
    bind_figures(db,candidates,targets,row["subject"],row["grade"],scope)
    db.execute(update(sessions).where(sessions.c.id==sid).values(questions=candidates,answers={},version=row["version"]+1))
    new=owner_row(db,uid,sid)
    db.commit()
    return view(new)

@router.post("/sessions/{sid}/abandon")
def abandon(sid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    lock(db,uid)
    no_cache(response)
    row=owner_row(db,uid,sid)
    if row["status"]=="active":
        db.execute(update(sessions).where(sessions.c.id==sid).values(status="abandoned",finished_at=datetime.now(UTC),version=row["version"]+1))
        row=owner_row(db,uid,sid)
    db.commit()
    return view(row)

@router.get("/statistics")
def statistics(request:Request,response:Response,subject:Annotated[str,Query(min_length=1,max_length=64)],
               grade:Annotated[int,Query(ge=5,le=11)],topic:Annotated[str|None,Query(max_length=96)]=None,
               scope:Annotated[str,Query(max_length=SCOPE_LENGTH)]=BASIC_SCOPE,db=Depends(database)):
    uid=require_account(request,db).id
    no_cache(response)
    catalog=catalog_topics(db,subject,grade,scope=scope)
    if catalog is None:
        raise HTTPException(404,"Subject not found")
    with stage("catalog_ids"):
        ids=catalog_items(db,subject,grade,topic,None,0,ids_only=True,catalog=catalog,scope=scope)
    base=(attempts.c.user_id==uid,attempts.c.subject==subject,attempts.c.grade==grade,
          func.coalesce(attempts.c.question["curriculum_scope"].as_string(),BASIC_SCOPE)==scope)
    if topic:base=(*base,attempts.c.knowledge_item_id.in_(ids))
    aggregate=db.execute(select(attempts.c.mode,func.count().label("total"),
        func.sum(case((attempts.c.correct,1),else_=0)).label("correct")).where(*base).group_by(attempts.c.mode)).mappings()
    counts={r["mode"]:{"total":r["total"],"correct":r["correct"]} for r in aggregate}
    for mode in ("exam","training"):
        counts.setdefault(mode,{"total":0,"correct":0})
    learned=db.scalar(select(func.count()).select_from(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id.in_(ids))) if ids else 0
    # Current published topics only; historical attempts count at their current topic links.
    names={UUID(t["id"]):t["name"] for t in catalog["topics"]} if catalog else {}
    weak=[]
    if ids and names:
        rows=db.execute(select(item_topics.c.topic_id,func.count().label("total"),
            func.sum(case((attempts.c.correct,0),else_=1)).label("errors"))
            .select_from(attempts.join(item_topics,attempts.c.knowledge_item_id==item_topics.c.knowledge_item_id))
            .where(*base,attempts.c.knowledge_item_id.in_(ids),item_topics.c.topic_id.in_(list(names)))
            .group_by(item_topics.c.topic_id)).mappings()
        weak=sorted([{"topic":names[r["topic_id"]],"total":r["total"],"errors":r["errors"]} for r in rows if r["errors"]],
                    key=lambda r:(-r["errors"]/r["total"],-r["errors"],r["topic"]))[:10]
    recent=list(db.execute(select(sessions.c.id,sessions.c.score,sessions.c.finished_at)
        .where(sessions.c.user_id==uid,sessions.c.subject==subject,sessions.c.grade==grade,
               sessions.c.mode=="exam",sessions.c.status=="completed",
               func.coalesce(sessions.c.questions[0]["curriculum_scope"].as_string(),BASIC_SCOPE)==scope,*( [select(attempts.c.id).where(attempts.c.session_id==sessions.c.id,attempts.c.knowledge_item_id.in_(ids)).exists()] if topic else []))
        .order_by(sessions.c.finished_at.desc()).limit(20)).mappings())
    mistakes=list(db.execute(select(attempts.c.question,attempts.c.selected_index,attempts.c.answered_at)
        .where(*base,attempts.c.correct.is_(False)).order_by(attempts.c.answered_at.desc()).limit(20)).mappings())
    return {"materials":len(ids),"learned":learned,"modes":counts,"weak_topics":weak,
        "exams":[{"id":str(r["id"]),"score":r["score"],"finished_at":r["finished_at"].isoformat()} for r in recent],
        "mistakes":[{**feedback(r["question"],r["selected_index"]),"answered_at":r["answered_at"].isoformat()} for r in mistakes]}

@router.get("/knowledge-map")
def knowledge_map(request:Request,response:Response,subject:Annotated[str,Query(min_length=1,max_length=64)],
                  grade:Annotated[int,Query(ge=5,le=11)],kind:Kind="all",
                  scope:Annotated[str,Query(max_length=SCOPE_LENGTH)]=BASIC_SCOPE,db=Depends(database)):
    uid=require_account(request,db).id
    no_cache(response)
    rows,_=pool(db,subject,grade,None,uid,scope=scope)
    rows=[r for r in rows if matches_type(r,kind)]
    ids={r["id"]:r["semantic_revision"] for r in rows}
    queue,*_=queue_data(db,uid,subject,grade,None,datetime.now(UTC),kind,scope=scope)
    due={UUID(c["knowledge_item_id"]) for c in queue if c["category"] in {"changed","error","overdue","due"}}
    learned={r["knowledge_item_id"] for r in db.execute(select(progress).where(progress.c.user_id==uid,
        progress.c.knowledge_item_id.in_(list(ids)))).mappings() if ids.get(r["knowledge_item_id"])==r["semantic_revision"]}
    last=db.execute(select(attempts.c.knowledge_item_id,attempts.c.semantic_revision,attempts.c.correct)
        .where(attempts.c.user_id==uid,attempts.c.knowledge_item_id.in_(list(ids))).distinct(attempts.c.knowledge_item_id)
        .order_by(attempts.c.knowledge_item_id,attempts.c.answered_at.desc(),attempts.c.id.desc())).mappings()
    answers={r["knowledge_item_id"]:r["correct"] for r in last if ids.get(r["knowledge_item_id"])==r["semantic_revision"]}
    catalog=catalog_topics(db,subject,grade,scope=scope)
    topics=catalog["topics"] if catalog else []
    members={t["id"]:set() for t in topics}
    for r in db.execute(select(item_topics.c.topic_id,item_topics.c.knowledge_item_id)
        .where(item_topics.c.knowledge_item_id.in_(list(ids)))).mappings():
        key=str(r["topic_id"])
        if key in members:
            members[key].add(r["knowledge_item_id"])
    # Roll up each direct membership to visible ancestors; sets avoid double counting.
    parents={t["id"]:t["parent_id"] for t in topics}
    for key,values in list(members.items()):
        parent=parents[key]
        while parent in members:
            members[parent].update(values)
            parent=parents[parent]
    result=[]
    for t in topics:
        m=members[t["id"]]
        tested=m.intersection(answers)
        result.append(dict(code=t["code"],name=t["name"],parent_id=t["parent_id"],id=t["id"],materials=len(m),
            reviewed=len(m&learned),tested=len(tested),correct=sum(answers[i] for i in tested),
            errors=sum(not answers[i] for i in tested),due=len(m&due)))
    return {"topics":result,"errors":sum(not v for v in answers.values())}

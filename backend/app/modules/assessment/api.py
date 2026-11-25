"""Authenticated training and exam state machines; correct answers stay server-side."""
from datetime import UTC,datetime
from typing import Annotated,Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import select,insert,update,text,func,case
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.service import catalog_items,catalog_topics
from app.modules.content.knowledge import item_topics
from app.modules.learning.models import progress,history
from app.modules.assessment.models import sessions,attempts
from app.modules.assessment.generator import generate,grade,public_question

router=APIRouter(prefix="/api/v1/assessment",dependencies=[Depends(local_enabled)])
Mode=Literal["training","exam"]
class Start(BaseModel):
    mode:Mode
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    topic:Annotated[str|None,Field(max_length=96)]=None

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

def pool(db,subject,level,topic):
    targets=catalog_items(db,subject,level,topic,None,0,internal=True)
    if targets is None:
        raise HTTPException(404,"Subject not found")
    whole=targets if not topic else catalog_items(db,subject,level,None,None,0,internal=True)
    return targets,whole

def feedback(question,answer):
    return {**public_question(question),"selected_index":answer,"correct_index":question["correct_index"],
            "correct":answer==question["correct_index"],"explanation":question["explanation"],
            "knowledge_item_id":question["knowledge_item_id"]}

def view(row):
    qs=row["questions"]
    answers=row["answers"]
    completed=row["status"]=="completed"
    result={"id":str(row["id"]),"mode":row["mode"],"status":row["status"],"subject":row["subject"],
        "grade":row["grade"],"topic":row["topic"],"version":row["version"],"answered":len(answers),
        "total":10 if row["mode"]=="exam" else None,"question":None,"feedback":None,
        "score":row["score"] if completed and row["mode"]=="exam" else None,"result":None}
    if row["status"]=="active":
        if row["mode"]=="training":
            q=qs[-1]
            result["question"]=public_question(q)
            if q["id"] in answers:
                result["feedback"]=feedback(q,answers[q["id"]])
        else:
            q=next((q for q in qs if q["id"] not in answers),None)
            if q:
                result["question"]=public_question(q)
    elif completed and row["mode"]=="exam":
        result["result"]=[feedback(q,answers[q["id"]]) for q in qs]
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

@router.post("/start")
def start(data:Start,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    lock(db,uid)
    no_cache(response)
    row=db.execute(select(sessions).where(sessions.c.user_id==uid,sessions.c.mode==data.mode,sessions.c.status=="active")).mappings().one_or_none()
    if row:
        # Never silently discard an active session.
        return view(row)
    db.execute(text("SELECT pg_advisory_xact_lock_shared(73501,2)"))
    targets,whole=pool(db,data.subject,data.grade,data.topic)
    questions=generate(targets,whole,limit=10 if data.mode=="exam" else 1)
    if not questions or data.mode=="exam" and len(questions)!=10:
        raise HTTPException(409,detail={"code":"insufficient_questions","available":len(questions),"required":10 if data.mode=="exam" else 1})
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
        vals.update(status="completed",finished_at=now,score=grade(sum(answers[x["id"]]==x["correct_index"] for x in qs)))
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
    targets,whole=pool(db,row["subject"],row["grade"],row["topic"])
    # Keep only the current question in the training session; history is normalized.
    recent=list(db.scalars(select(attempts.c.knowledge_item_id).where(attempts.c.session_id==sid)
        .order_by(attempts.c.answered_at.desc(),attempts.c.id).limit(20)))
    candidates=[]
    for count in (len(recent),1,0):
        candidates=generate(targets,whole,recent[:count],limit=1)
        if candidates:
            break
    if not candidates:
        raise HTTPException(409,detail={"code":"insufficient_questions","available":0,"required":1})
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
               grade:Annotated[int,Query(ge=5,le=11)],db=Depends(database)):
    uid=require_account(request,db).id
    no_cache(response)
    targets,_=pool(db,subject,grade,None)
    ids=[x["id"] for x in targets]
    base=(attempts.c.user_id==uid,attempts.c.subject==subject,attempts.c.grade==grade)
    aggregate=db.execute(select(attempts.c.mode,func.count().label("total"),
        func.sum(case((attempts.c.correct,1),else_=0)).label("correct")).where(*base).group_by(attempts.c.mode)).mappings()
    counts={r["mode"]:{"total":r["total"],"correct":r["correct"]} for r in aggregate}
    for mode in ("exam","training"):
        counts.setdefault(mode,{"total":0,"correct":0})
    learned=db.scalar(select(func.count()).select_from(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id.in_(ids))) if ids else 0
    # Current published topics only; historical attempts count at their current topic links.
    catalog=catalog_topics(db,subject,grade)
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
               sessions.c.mode=="exam",sessions.c.status=="completed")
        .order_by(sessions.c.finished_at.desc()).limit(20)).mappings())
    mistakes=list(db.execute(select(attempts.c.question,attempts.c.selected_index,attempts.c.answered_at)
        .where(*base,attempts.c.correct.is_(False)).order_by(attempts.c.answered_at.desc()).limit(20)).mappings())
    return {"materials":len(ids),"learned":learned,"modes":counts,"weak_topics":weak,
        "exams":[{"id":str(r["id"]),"score":r["score"],"finished_at":r["finished_at"].isoformat()} for r in recent],
        "mistakes":[{**feedback(r["question"],r["selected_index"]),"answered_at":r["answered_at"].isoformat()} for r in mistakes]}

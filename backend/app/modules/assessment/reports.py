"""Quality reports: trust only the stored attempt; exams expose attempts after completion."""
from datetime import UTC,datetime
from typing import Annotated,Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import select,update,text
from sqlalchemy.dialects.postgresql import insert
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.identity.roles import has_permission,log_action
from app.modules.assessment.models import attempts,reports
from app.modules.content.knowledge import items

router=APIRouter(prefix="/api/v1",dependencies=[Depends(local_enabled)])
Reason=Literal["wrong_answer","ambiguous","other"]
Status=Literal["open","resolved","rejected"]

class ReportInput(BaseModel):
    reason:Reason="wrong_answer"
    comment:Annotated[str,Field(max_length=1000)]=""

class ResolveInput(BaseModel):
    status:Literal["resolved","rejected"]
    resolution:Annotated[str,Field(min_length=1,max_length=1000)]

def admin(request,db,permission="reports.view"):
    account=require_account(request,db)
    if not has_permission(db,account.id,permission):
        raise HTTPException(403,"Administrator access required")
    return account

def own_attempt(db,uid,qid):
    row=db.execute(select(attempts.c.id).where(attempts.c.id==qid,attempts.c.user_id==uid)).scalar_one_or_none()
    if row is None:
        raise HTTPException(404,"Answered question not found")

def own_report(db,qid):
    row=db.execute(select(reports.c.attempt_id,reports.c.status).where(reports.c.attempt_id==qid)).mappings().one_or_none()
    return {"reported":True,"status":row["status"]} if row else {"reported":False,"status":None}

@router.get("/assessment/questions/{qid}/report")
def get_report(qid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    own_attempt(db,uid,qid)
    response.headers["Cache-Control"]="no-store"
    return own_report(db,qid)

@router.post("/assessment/questions/{qid}/report")
def report(qid:UUID,data:ReportInput,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id
    own_attempt(db,uid,qid)
    db.execute(insert(reports).values(attempt_id=qid,reason=data.reason,comment=data.comment.strip(),status="open").on_conflict_do_nothing(index_elements=[reports.c.attempt_id]))
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return own_report(db,qid)

@router.get("/admin/question-reports")
def list_reports(request:Request,response:Response,status:Status="open",
                 limit:Annotated[int,Query(ge=1,le=100)]=50,
                 offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    admin(request,db)
    response.headers["Cache-Control"]="no-store"
    rows=db.execute(select(reports,attempts.c.question,attempts.c.selected_index,attempts.c.subject,attempts.c.grade,
        attempts.c.topic,attempts.c.mode,attempts.c.semantic_revision,attempts.c.knowledge_item_id,
        items.c.external_id,items.c.semantic_revision.label("current_revision"))
        .select_from(reports.join(attempts,reports.c.attempt_id==attempts.c.id).join(items,items.c.id==attempts.c.knowledge_item_id))
        .where(reports.c.status==status).order_by(reports.c.created_at.desc(),reports.c.attempt_id).offset(offset).limit(limit)).mappings()
    return [{k:v.isoformat() if isinstance(v,datetime) else str(v) if isinstance(v,UUID) else v
             for k,v in row.items() if k!="resolved_by"} for row in rows]

@router.put("/admin/question-reports/{qid}")
def resolve(qid:UUID,data:ResolveInput,request:Request,response:Response,db=Depends(database)):
    actor=admin(request,db,"reports.resolve")
    note=data.resolution.strip()
    if not note:
        raise HTTPException(422,"Resolution required")
    # Serialize role revocation with admin writes.
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    if not has_permission(db,actor.id,"reports.resolve"):
        raise HTTPException(403,"Administrator access required")
    changed=db.execute(update(reports).where(reports.c.attempt_id==qid,reports.c.status=="open")
        .values(status=data.status,resolution=note,resolved_by=actor.id,resolved_at=datetime.now(UTC)))
    if changed.rowcount!=1:
        raise HTTPException(409,"Report missing or already closed")
    log_action(db,actor.id,"reports.resolve",qid,{"status":data.status,"resolution":note})
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return {"status":data.status}

from datetime import UTC,datetime
from app.perf import stage
from typing import Annotated,Literal
from uuid import UUID,uuid5,NAMESPACE_URL
from functools import lru_cache
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field
from sqlalchemy import select,insert,update,text,delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app.modules.users.service import get_profile
from app.modules.users.exclusions import filter_excluded,excluded_ids
from app.modules.learning.queue import day_window,classify,daily_selection,DEFAULT_LIMIT
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.service import catalog_items
from app.modules.content.scope import BASIC_SCOPE,SCOPE_LENGTH
from app.modules.learning.models import progress,history,favorites
from app.modules.assessment.models import attempts
from app.modules.learning.scheduler import review,configuration,VERSION

router=APIRouter(prefix="/api/v1/learning",dependencies=[Depends(local_enabled)])
@lru_cache(maxsize=32768)
def stable_card_id(item_id,direction):
    return str(uuid5(NAMESPACE_URL,f"zubrika:{item_id}:{direction}"))

def card_for(item,direction):
    year=item["attributes"].get("year")
    if item.get("manual_card"):
        manual=item["manual_card"]
        front,back=manual["front"],manual["back"]
        if direction=="reverse":front,back=back,front
    elif direction=="reverse":
        if item["type"]!="term":
            return None
        front,back=item["description"],item["title"]
    elif item["type"]=="event" and type(year) is int:
        front=item["title"]
        back=f"{abs(year)} год"+(" до н. э." if year<0 else "")
    else:
        front,back=item["title"],item["description"]
    return {"card_id":stable_card_id(item["id"],direction),
        "knowledge_item_id":str(item["id"]),"direction":direction,"front":front,"back":back,
        "explanation":(item.get("manual_card") or {}).get("explanation",item["description"]),"semantic_revision":item["semantic_revision"]}

def available(db,subject,grade,topic,*,scope=BASIC_SCOPE):
    rows=catalog_items(db,subject,grade,topic,None,0,internal=True,learning_only=True,scope=scope)
    if rows is None:
        raise HTTPException(404,"Subject not found")
    return rows

Kind=Literal["all","event","term","person","phenomenon","period","document","organization","cause_consequence","geography"]

def queue_data(db,uid,subject,grade,topic,now,kind="all",include_reviewed=True,*,scope=BASIC_SCOPE):
    with stage("profile"):
        _,settings=get_profile(db,uid)
    start,end,day=day_window(now,settings.timezone)
    limit=settings.daily_review_limit or DEFAULT_LIMIT
    reviewed=set(db.scalars(select(history.c.knowledge_item_id).where(
        history.c.user_id==uid,history.c.reviewed_at>=start,history.c.reviewed_at<end).distinct())) if include_reviewed else set()
    states={r["knowledge_item_id"]:r for r in db.execute(select(progress.c.knowledge_item_id,progress.c.semantic_revision,progress.c.version,progress.c.next_review_at,progress.c.updated_at).where(progress.c.user_id==uid)).mappings()}
    starred=set(db.scalars(select(favorites.c.knowledge_item_id).where(favorites.c.user_id==uid)))
    latest_attempts=db.execute(select(attempts.c.knowledge_item_id,attempts.c.correct,attempts.c.answered_at,attempts.c.semantic_revision)
        .where(attempts.c.user_id==uid).distinct(attempts.c.knowledge_item_id)
        .order_by(attempts.c.knowledge_item_id,attempts.c.answered_at.desc(),attempts.c.id.desc())).mappings()
    errors={r["knowledge_item_id"]:r for r in latest_attempts if not r["correct"]}
    result=[]
    priorities={"overdue":0,"changed":1,"error":2,"due":3,"new":4,"later_today":5,"future":6}
    hidden=excluded_ids(db,uid)
    with stage("catalog"):
        rows=available(db,subject,grade,topic,scope=scope)
    for item in rows:
        if settings.honor_exclusions and item["id"] in hidden:
            continue
        if kind!="all" and item["type"]!=kind:
            continue
        state=states.get(item["id"])
        category=classify(state,item["semantic_revision"],now,end,start)
        error=errors.get(item["id"])
        if category not in {"changed","overdue"} and error and error["semantic_revision"]==item["semantic_revision"] and (state is None or state["updated_at"]<error["answered_at"]):
            category="error"
        direction="reverse" if (item["type"]=="term" or item.get("manual_card")) and state and state["version"]%2 else "forward"
        card=card_for(item,direction)
        card.update(version=state["version"] if state else 0,
                    due=category in {"new","changed","overdue","due","error"},category=category,
                    favorite=item["id"] in starred,excluded=item["id"] in hidden,
                    next_review_at=state["next_review_at"].isoformat() if state else None,
                    priority=priorities[category])
        result.append(card)
    result.sort(key=lambda c:(c["priority"],c["next_review_at"] or "",c["front"],c["card_id"]))
    return result,reviewed,limit,day,settings.timezone

@router.get("/cards")
def cards(request:Request,response:Response,subject:Annotated[str,Query(min_length=1,max_length=64)],
          grade:Annotated[int,Query(ge=5,le=11)],topic:Annotated[str|None,Query(max_length=96)]=None,
          mode:Literal["all","due","today","favorites","difficult"]="all",kind:Kind="all",order:Literal["priority","sequential","random"]="priority",offset:Annotated[int,Query(ge=0,le=100000)]=0,skip:Annotated[str,Query(max_length=18500)]="",collection:UUID|None=None,
          scope:Annotated[str,Query(max_length=SCOPE_LENGTH)]=BASIC_SCOPE,db=Depends(database)):
    account=require_account(request,db)
    with stage("queue"):
        result,reviewed,limit,_,_=queue_data(db,account.id,subject,grade,topic,datetime.now(UTC),kind,include_reviewed=mode=="today",scope=scope)
    if collection:
        from app.modules.users.study_tools import collection_ids
        selected=collection_ids(db,account.id,collection)
        result=[c for c in result if c["knowledge_item_id"] in selected]
    if mode=="difficult":
        result=[c for c in result if c["category"] in {"error","changed","overdue"}]
    elif mode=="due":
        result=[c for c in result if c["due"]]
    elif mode=="today":
        result=daily_selection(result,reviewed,limit)
    elif mode=="favorites":
        result=[c for c in result if c["favorite"]]
    response.headers["Cache-Control"]="no-store"
    if skip:
        try:skipped={str(UUID(v)) for v in skip.split(",")}
        except ValueError:raise HTTPException(422,"Invalid skipped material IDs")
        if len(skipped)>500:raise HTTPException(422,"Too many skipped materials")
        result=[c for c in result if c["knowledge_item_id"] not in skipped]
    if mode not in {"today","due"}:
        if order=="sequential":result.sort(key=lambda c:(c["front"].casefold(),c["card_id"]))
        elif order=="random":
            from random import Random
            Random(str(account.id)+datetime.now(UTC).date().isoformat()).shuffle(result)
    # All card fields are already JSON primitives; avoid FastAPI recursive jsonable_encoder.
    with stage("encode"):
        return JSONResponse(result[offset:offset+100],headers={"Cache-Control":"no-store"})

@router.get("/today")
def today(request:Request,response:Response,subject:Annotated[str,Query(min_length=1,max_length=64)],
          grade:Annotated[int,Query(ge=5,le=11)],topic:Annotated[str|None,Query(max_length=96)]=None,kind:Kind="all",
          scope:Annotated[str,Query(max_length=SCOPE_LENGTH)]=BASIC_SCOPE,db=Depends(database)):
    account=require_account(request,db)
    rows,reviewed,limit,day,timezone=queue_data(db,account.id,subject,grade,topic,datetime.now(UTC),kind,scope=scope)
    counts={k:sum(c["category"]==k for c in rows) for k in ("changed","error","overdue","due","new","later_today","future")}
    response.headers["Cache-Control"]="no-store"
    return {**counts,"favorites":sum(c["favorite"] for c in rows),"reviewed_today":len(reviewed),
            "daily_limit":limit,"available_now":len(daily_selection(rows,reviewed,limit)),
            "date":day,"timezone":timezone}

class FavoriteInput(BaseModel):
    favorite:bool
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    scope:Annotated[str,Field(max_length=SCOPE_LENGTH)]=BASIC_SCOPE

@router.put("/favorites/{item_id}")
def favorite(item_id:UUID,data:FavoriteInput,request:Request,response:Response,db=Depends(database)):
    account=require_account(request,db)
    keys={"user_id":account.id,"knowledge_item_id":item_id}
    if data.favorite:
        db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
        if not any(r["id"]==item_id for r in available(db,data.subject,data.grade,None,scope=data.scope)):
            raise HTTPException(404,"Material unavailable")
        db.execute(pg_insert(favorites).values(**keys).on_conflict_do_nothing())
    else:
        db.execute(delete(favorites).filter_by(**keys))
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return {"knowledge_item_id":str(item_id),"favorite":data.favorite}

class ReviewInput(BaseModel):
    request_id:UUID
    knowledge_item_id:UUID
    card_id:UUID
    direction:Literal["forward","reverse"]
    semantic_revision:Annotated[int,Field(ge=1,strict=True)]
    version:Annotated[int,Field(ge=0,strict=True)]
    rating:Annotated[int,Field(ge=1,le=4,strict=True)]
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    scope:Annotated[str,Field(max_length=SCOPE_LENGTH)]=BASIC_SCOPE
    topic:Annotated[str|None,Field(max_length=96)]=None

@router.post("/review")
def submit(data:ReviewInput,request:Request,response:Response,db=Depends(database)):
    account=require_account(request,db)
    uid=account.id
    # Serialize per user; duplicate requests return original result.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),{"key":f"learning:{uid}"})
    prior=db.execute(select(history).where(history.c.user_id==uid,history.c.request_id==data.request_id)).mappings().one_or_none()
    response.headers["Cache-Control"]="no-store"
    if prior:
        if (prior["knowledge_item_id"],prior["card_id"],prior["rating"],prior["semantic_revision"])!=(data.knowledge_item_id,data.card_id,data.rating,data.semantic_revision):
            raise HTTPException(409,"Request ID reused")
        return prior["result"]
    # Serialize against CSV writes to prevent rating a stale semantic revision.
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    item=next((r for r in filter_excluded(db,uid,available(db,data.subject,data.grade,data.topic,scope=data.scope)) if r["id"]==data.knowledge_item_id),None)
    if not item:
        raise HTTPException(404,"Material unavailable")
    card=card_for(item,data.direction)
    if not card or card["card_id"]!=str(data.card_id) or item["semantic_revision"]!=data.semantic_revision:
        raise HTTPException(409,"Card changed; refresh")
    keys={"user_id":uid,"knowledge_item_id":item["id"]}
    old=db.execute(select(progress).filter_by(**keys)).mappings().one_or_none()
    version=old["version"] if old else 0
    if version!=data.version:
        raise HTTPException(409,"Review state changed; refresh")
    now=datetime.now(UTC)
    state=old["scheduler_state"] if old and old["semantic_revision"]==item["semantic_revision"] else None
    before,after,due=review(state,data.rating,now)
    values=dict(semantic_revision=item["semantic_revision"],version=version+1,scheduler_state=after,
                scheduler_version=VERSION,next_review_at=due,updated_at=now)
    if old:
        db.execute(update(progress).filter_by(**keys).values(**values))
    else:
        db.execute(insert(progress).values(**keys,**values))
    result={"version":version+1,"next_review_at":due.isoformat(),"knowledge_item_id":str(item["id"])}
    db.execute(insert(history).values(**keys,request_id=data.request_id,card_id=data.card_id,
        semantic_revision=data.semantic_revision,rating=data.rating,reviewed_at=now,scheduler_version=VERSION,
        scheduler_config=configuration(),state_before=before,state_after=after,card_snapshot=card,result=result))
    db.commit()
    return result

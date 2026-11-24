from datetime import UTC,datetime
from typing import Annotated,Literal
from uuid import UUID,uuid5,NAMESPACE_URL
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field
from sqlalchemy import select,insert,update,text
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.content.service import catalog_items
from app.modules.learning.models import progress,history
from app.modules.learning.scheduler import review,configuration,VERSION

router=APIRouter(prefix="/api/v1/learning",dependencies=[Depends(local_enabled)])
def card_for(item,direction):
    year=item["attributes"].get("year")
    if direction=="reverse":
        if item["type"]!="term":
            return None
        front,back=item["description"],item["title"]
    elif item["type"]=="event" and type(year) is int:
        front=item["title"]
        back=f"{abs(year)} год"+(" до н. э." if year<0 else "")
    else:
        front,back=item["title"],item["description"]
    return {"card_id":str(uuid5(NAMESPACE_URL,f"zubrika:{item['id']}:{direction}")),
        "knowledge_item_id":str(item["id"]),"direction":direction,"front":front,"back":back,
        "explanation":item["description"],"semantic_revision":item["semantic_revision"]}

def available(db,subject,grade,topic):
    rows=catalog_items(db,subject,grade,topic,None,0,internal=True)
    if rows is None:
        raise HTTPException(404,"Subject not found")
    return rows

@router.get("/cards")
def cards(request:Request,response:Response,subject:Annotated[str,Query(min_length=1,max_length=64)],
          grade:Annotated[int,Query(ge=5,le=11)],topic:Annotated[str|None,Query(max_length=96)]=None,
          mode:Literal["all","due"]="all",db=Depends(database)):
    account=require_account(request,db)
    now=datetime.now(UTC)
    states={r["knowledge_item_id"]:r for r in db.execute(select(progress).where(progress.c.user_id==account.id)).mappings()}
    result=[]
    for item in available(db,subject,grade,topic):
        state=states.get(item["id"])
        changed=state is not None and state["semantic_revision"]!=item["semantic_revision"]
        due=state is None or changed or state["next_review_at"]<=now
        if mode=="due" and not due:
            continue
        # One direction per item per queue; term reverse available in next learning round.
        direction="reverse" if item["type"]=="term" and state and state["version"]%2 else "forward"
        card=card_for(item,direction)
        card.update(version=state["version"] if state else 0,due=due,
                    next_review_at=state["next_review_at"].isoformat() if state else None,
                    priority=0 if changed else 1 if state and due else 2 if not state else 3)
        result.append(card)
    result.sort(key=lambda c:(c["priority"],c["next_review_at"] or "",c["front"],c["card_id"]))
    response.headers["Cache-Control"]="no-store"
    return result[:100]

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
    item=next((r for r in available(db,data.subject,data.grade,data.topic) if r["id"]==data.knowledge_item_id),None)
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

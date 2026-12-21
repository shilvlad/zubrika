"""Private decks, explicit moderated publication, independent copies."""
from uuid import UUID,uuid4
from typing import Annotated,Literal
from datetime import datetime,UTC
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from pydantic import BaseModel,Field
from sqlalchemy import Table,Column,Uuid,String,Integer,SmallInteger,Text,DateTime,ForeignKey,CheckConstraint,UniqueConstraint,func,select,insert,update,delete,text
from sqlalchemy.dialects.postgresql import JSONB,insert as pg_insert
from app.db import Base
from app.modules.identity.api import database,local_enabled,require_account
from app.modules.identity.roles import has_permission,log_action
from app.modules.learning.models import progress,history
from app.modules.learning.scheduler import configuration
from app.modules.content.knowledge import items
from app.modules.content.scope import BASIC_SCOPE,SCOPE_LENGTH
from app.modules.content.service import catalog_items
from random import SystemRandom
from app.modules.learning.scheduler import review,VERSION

router=APIRouter(prefix="/api/v1",dependencies=[Depends(local_enabled)])
decks=Table("personal_decks",Base.metadata,Column("id",Uuid,primary_key=True),Column("owner_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),Column("name",String(120),nullable=False),Column("subject",String(120),nullable=False),Column("grade",SmallInteger,nullable=False),Column("created_at",DateTime(timezone=True),server_default=func.now(),nullable=False),schema="users")
cards=Table("personal_cards",Base.metadata,Column("id",Uuid,primary_key=True),Column("deck_id",Uuid,ForeignKey("users.personal_decks.id",ondelete="CASCADE"),nullable=False),Column("front",Text,nullable=False),Column("back",Text,nullable=False),Column("explanation",Text,nullable=False),Column("revision",Integer,nullable=False),Column("options",JSONB,nullable=False),schema="users")
published=Table("shared_decks",Base.metadata,Column("id",Uuid,primary_key=True),Column("deck_id",Uuid,ForeignKey("users.personal_decks.id",ondelete="CASCADE"),unique=True,nullable=False),Column("snapshot",JSONB,nullable=False),Column("status",String(16),nullable=False),Column("revision",Integer,nullable=False),Column("note",Text,nullable=False),Column("updated_at",DateTime(timezone=True),server_default=func.now(),nullable=False),schema="users")
likes=Table("shared_deck_likes",Base.metadata,Column("shared_id",Uuid,ForeignKey("users.shared_decks.id",ondelete="CASCADE"),primary_key=True),Column("account_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),schema="users")
flags=Table("shared_deck_flags",Base.metadata,Column("shared_id",Uuid,ForeignKey("users.shared_decks.id",ondelete="CASCADE"),primary_key=True),Column("account_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),Column("comment",String(500),nullable=False),schema="users")
class DeckInput(BaseModel):
    name:Annotated[str,Field(min_length=1,max_length=120)]
    subject:Annotated[str,Field(min_length=1,max_length=120)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
class CardInput(BaseModel):
    front:Annotated[str,Field(min_length=1,max_length=1000)]
    back:Annotated[str,Field(min_length=1,max_length=2000)]
    explanation:Annotated[str,Field(max_length=2000)]=""
    options:Annotated[list[str],Field(max_length=3)]=[]
class Rating(BaseModel):
    request_id:UUID
    rating:Annotated[int,Field(ge=1,le=4,strict=True)]
    revision:Annotated[int,Field(ge=1)]
    version:Annotated[int,Field(ge=0)]
class Decision(BaseModel):
    status:Literal["approved","rejected","withdrawn"]
    revision:Annotated[int,Field(ge=1)]
    note:Annotated[str,Field(min_length=1,max_length=500)]
class Flag(BaseModel):
    comment:Annotated[str,Field(min_length=1,max_length=500)]

def lock(db):
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
def owner(db,uid,did):
    row=db.execute(select(decks).where(decks.c.id==did,decks.c.owner_id==uid)).mappings().one_or_none()
    if row is None:raise HTTPException(404,"Deck not found")
    return dict(row)
def owned_card(db,did,cid):
    row=db.execute(select(cards).where(cards.c.deck_id==did,cards.c.id==cid)).mappings().one_or_none()
    if row is None:raise HTTPException(404,"Card not found")
    return dict(row)
def clean(data):
    r=data.model_dump()
    for k,v in r.items():
        if isinstance(v,str):
            if "\x00" in v:raise HTTPException(422,"Invalid text")
            r[k]=v.strip()
    if any(not r[k] for k in ("name","subject","front","back") if k in r):
        raise HTTPException(422,"Empty text")
    if "options" in r:
        r["options"]=[v.strip() for v in r["options"]]
        if r["options"] and (len(r["options"])!=3 or any(not v or len(v)>2000 or "\x00" in v for v in r["options"]) or len({v.casefold() for v in [r["back"],*r["options"]]})!=4):
            raise HTTPException(422,"Provide three distinct incorrect options or none")
    return r
def list_cards(db,did):
    return [dict(r) for r in db.execute(select(cards).where(cards.c.deck_id==did).order_by(cards.c.id)).mappings()]
def count(db,table,condition):
    return db.scalar(select(func.count()).select_from(table).where(condition))
def deck_limit(db,uid):
    if count(db,decks,decks.c.owner_id==uid)>=100:raise HTTPException(409,"Deck limit reached")
def no_cache(response):response.headers["Cache-Control"]="no-store"
@router.get("/personal/decks")
def my_decks(request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;no_cache(response)
    return [dict(r) for r in db.execute(select(decks.c.id,decks.c.name,decks.c.subject,decks.c.grade,published.c.status.label("publication_status"),select(func.count()).select_from(cards).where(cards.c.deck_id==decks.c.id).correlate(decks).scalar_subquery().label("card_count")).outerjoin(published,published.c.deck_id==decks.c.id).where(decks.c.owner_id==uid).order_by(decks.c.created_at.desc())).mappings()]
@router.post("/personal/decks")
def create_deck(data:DeckInput,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);deck_limit(db,uid)
    did=uuid4();db.execute(insert(decks).values(id=did,owner_id=uid,**clean(data)));db.commit();no_cache(response);return {"id":did}
@router.put("/personal/decks/{did}")
def edit_deck(did:UUID,data:DeckInput,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did);db.execute(update(decks).where(decks.c.id==did).values(**clean(data)));db.commit();no_cache(response);return {"id":did}
@router.delete("/personal/decks/{did}")
def remove_deck(did:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did)
    ids=select(cards.c.id).where(cards.c.deck_id==did)
    db.execute(delete(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id.in_(ids)))
    db.execute(delete(decks).where(decks.c.id==did));db.commit();no_cache(response);return {"deleted":True}
@router.get("/personal/decks/{did}/cards")
def my_cards(did:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;owner(db,uid,did);no_cache(response)
    rows=list_cards(db,did)
    states={r["knowledge_item_id"]:r for r in db.execute(select(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id.in_([r["id"] for r in rows]))).mappings()}
    for r in rows:
        state=states.get(r["id"]);r["version"]=state["version"] if state else 0
        r["due"]=not state or state["semantic_revision"]!=r["revision"] or state["next_review_at"]<=datetime.now(UTC)
    return rows
@router.post("/personal/decks/{did}/cards")
def add_card(did:UUID,data:CardInput,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did)
    if count(db,cards,cards.c.deck_id==did)>=500:raise HTTPException(409,"Card limit reached")
    cid=uuid4();db.execute(insert(cards).values(id=cid,deck_id=did,revision=1,**clean(data)));db.commit();no_cache(response);return {"id":cid}
@router.put("/personal/decks/{did}/cards/{cid}")
def edit_card(did:UUID,cid:UUID,data:CardInput,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did);old=owned_card(db,did,cid);values=clean(data)
    db.execute(update(cards).where(cards.c.id==cid).values(**values,revision=old["revision"]+int(any(old[k]!=v for k,v in values.items()))));db.commit();no_cache(response);return {"id":cid}
@router.delete("/personal/decks/{did}/cards/{cid}")
def remove_card(did:UUID,cid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did);owned_card(db,did,cid)
    db.execute(delete(progress).where(progress.c.user_id==uid,progress.c.knowledge_item_id==cid))
    db.execute(delete(cards).where(cards.c.id==cid));db.commit();no_cache(response);return {"deleted":True}
@router.post("/personal/decks/{did}/cards/{cid}/review")
def rate(did:UUID,cid:UUID,data:Rating,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did);card=owned_card(db,did,cid)
    keys={"user_id":uid,"knowledge_item_id":cid}
    prior=db.execute(select(history).where(history.c.user_id==uid,history.c.request_id==data.request_id)).mappings().one_or_none()
    if prior:
        if prior["knowledge_item_id"]!=cid or prior["rating"]!=data.rating or prior["semantic_revision"]!=data.revision:raise HTTPException(409,"Request ID reused")
        no_cache(response);return prior["result"]
    old=db.execute(select(progress).filter_by(**keys)).mappings().one_or_none()
    version=old["version"] if old else 0
    if version!=data.version or card["revision"]!=data.revision:raise HTTPException(409,"Card changed; reload")
    now=datetime.now(UTC)
    before,after,due=review(old["scheduler_state"] if old and old["semantic_revision"]==data.revision else None,data.rating,now)
    values=dict(semantic_revision=data.revision,version=version+1,scheduler_state=after,scheduler_version=VERSION,next_review_at=due,updated_at=now)
    db.execute(pg_insert(progress).values(**keys,**values).on_conflict_do_update(index_elements=[progress.c.user_id,progress.c.knowledge_item_id],set_=values))
    result={"version":version+1,"next_review_at":due.isoformat()}
    db.execute(insert(history).values(**keys,request_id=data.request_id,card_id=cid,semantic_revision=data.revision,rating=data.rating,reviewed_at=now,scheduler_version=VERSION,scheduler_config=configuration(),state_before=before,state_after=after,card_snapshot={k:card[k] for k in ("front","back","explanation")},result=result))
    db.commit();no_cache(response);return result
@router.post("/personal/decks/{did}/publish")
def publish(did:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);deck=owner(db,uid,did);rows=list_cards(db,did)
    if not rows:raise HTTPException(422,"Empty deck")
    snapshot={k:deck[k] for k in ("name","subject","grade")}
    snapshot["cards"]=[{k:r[k] for k in ("front","back","explanation","options")} for r in rows]
    old=db.execute(select(published).where(published.c.deck_id==did)).mappings().one_or_none()
    sid=old["id"] if old else uuid4()
    values=dict(snapshot=snapshot,status="pending",revision=old["revision"]+1 if old else 1,note="",updated_at=datetime.now(UTC))
    db.execute(pg_insert(published).values(id=sid,deck_id=did,**values).on_conflict_do_update(index_elements=[published.c.deck_id],set_=values))
    db.execute(delete(flags).where(flags.c.shared_id==sid))
    db.commit();no_cache(response);return {"id":sid,"status":"pending"}
@router.post("/personal/decks/{did}/withdraw")
def withdraw(did:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did)
    db.execute(update(published).where(published.c.deck_id==did).values(status="withdrawn",updated_at=datetime.now(UTC)));db.commit();no_cache(response);return {"status":"withdrawn"}
def shared(db,sid):
    r=db.execute(select(published).where(published.c.id==sid,published.c.status=="approved")).mappings().one_or_none()
    if not r:raise HTTPException(404,"Published deck not found")
    return r
@router.get("/community/decks")
def community(request:Request,response:Response,search:Annotated[str,Query(max_length=120)]="",grade:Annotated[int|None,Query(ge=5,le=11)]=None,sort:Literal["popular","new"]="popular",offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    uid=require_account(request,db).id;no_cache(response)
    n=select(func.count()).where(likes.c.shared_id==published.c.id).correlate(published).scalar_subquery()
    liked=select(likes.c.shared_id).where(likes.c.shared_id==published.c.id,likes.c.account_id==uid).exists()
    q=select(published.c.id,published.c.snapshot,n.label("likes"),liked.label("liked")).where(published.c.status=="approved")
    if search.strip():q=q.where(published.c.snapshot["name"].astext.icontains(search.strip(),autoescape=True)|published.c.snapshot["subject"].astext.icontains(search.strip(),autoescape=True))
    if grade is not None:q=q.where(published.c.snapshot["grade"].as_integer()==grade)
    q=q.order_by(*([n.desc()] if sort=="popular" else []),published.c.updated_at.desc(),published.c.id).offset(offset).limit(30)
    return [{"id":r["id"],"name":r["snapshot"]["name"],"subject":r["snapshot"]["subject"],"grade":r["snapshot"]["grade"],"count":len(r["snapshot"]["cards"]),"likes":r["likes"],"liked":r["liked"]} for r in db.execute(q).mappings()]
@router.get("/community/decks/{sid}")
def details(sid:UUID,request:Request,response:Response,db=Depends(database)):
    require_account(request,db);no_cache(response);return shared(db,sid)["snapshot"]
@router.put("/community/decks/{sid}/like")
def like(sid:UUID,request:Request,response:Response,value:bool=True,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);shared(db,sid);keys=dict(shared_id=sid,account_id=uid)
    if value:db.execute(pg_insert(likes).values(**keys).on_conflict_do_nothing())
    else:db.execute(delete(likes).filter_by(**keys))
    db.commit();no_cache(response);return {"liked":value}
@router.post("/community/decks/{sid}/copy")
def copy(sid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);deck_limit(db,uid);s=shared(db,sid)["snapshot"];did=uuid4()
    db.execute(insert(decks).values(id=did,owner_id=uid,**{k:s[k] for k in ("name","subject","grade")}))
    db.execute(insert(cards),[dict(id=uuid4(),deck_id=did,revision=1,**r) for r in s["cards"]]);db.commit();no_cache(response);return {"id":did}
@router.post("/community/decks/{sid}/report")
def flag(sid:UUID,data:Flag,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);shared(db,sid)
    if not data.comment.strip():raise HTTPException(422,"Empty comment")
    db.execute(pg_insert(flags).values(shared_id=sid,account_id=uid,comment=data.comment.strip()).on_conflict_do_nothing());db.commit();no_cache(response);return {"reported":True}
def moderator(request,db):
    actor=require_account(request,db)
    if not has_permission(db,actor.id,"community.moderate"):raise HTTPException(403,"Moderation permission required")
    return actor
@router.get("/admin/community")
def moderation(request:Request,response:Response,offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    moderator(request,db);no_cache(response)
    rows=db.execute(select(published).where((published.c.status=="pending")|((published.c.status=="approved")&select(flags.c.shared_id).where(flags.c.shared_id==published.c.id).exists())).order_by(published.c.updated_at,published.c.id).offset(offset).limit(20)).mappings()
    return [{"id":r["id"],"snapshot":r["snapshot"],"status":r["status"],"revision":r["revision"],"reports":list(db.scalars(select(flags.c.comment).where(flags.c.shared_id==r["id"]).limit(50)))} for r in rows]
@router.put("/admin/community/{sid}")
def decide(sid:UUID,data:Decision,request:Request,response:Response,db=Depends(database)):
    lock(db);actor=moderator(request,db)
    if not data.note.strip():raise HTTPException(422,"Decision required")
    allowed=["pending"] if data.status in ("approved","rejected") else ["pending","approved"]
    changed=db.execute(update(published).where(published.c.id==sid,published.c.revision==data.revision,published.c.status.in_(allowed)).values(status=data.status,note=data.note.strip(),updated_at=datetime.now(UTC)))
    if changed.rowcount!=1:raise HTTPException(409,"Publication changed")
    log_action(db,actor.id,"community."+data.status,sid,{"revision":data.revision,"note":data.note.strip()})
    db.commit();no_cache(response);return {"status":data.status}

# Private assessments use independent snapshots; no shared-content attempt rows or moderation exposure.
rounds=Table("personal_rounds",Base.metadata,Column("id",Uuid,primary_key=True),Column("owner_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),Column("deck_id",Uuid,ForeignKey("users.personal_decks.id",ondelete="CASCADE"),nullable=False),Column("mode",String(16),nullable=False),Column("status",String(16),nullable=False),Column("questions",JSONB,nullable=False),Column("answers",JSONB,nullable=False),Column("version",Integer,nullable=False),Column("created_at",DateTime(timezone=True),server_default=func.now(),nullable=False),schema="users")
class RoundStart(BaseModel):
    mode:Literal["training","exam"]
class RoundAnswer(BaseModel):
    question_id:UUID
    selected_index:Annotated[int,Field(ge=0,le=3,strict=True)]
    version:Annotated[int,Field(ge=0,strict=True)]
class CopyOfficial(BaseModel):
    knowledge_item_id:UUID
    subject:Annotated[str,Field(min_length=1,max_length=64)]
    grade:Annotated[int,Field(ge=5,le=11,strict=True)]
    scope:Annotated[str,Field(max_length=SCOPE_LENGTH)]=BASIC_SCOPE
@router.post("/personal/decks/{did}/copy-official")
def copy_official(did:UUID,data:CopyOfficial,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did)
    row=next((r for r in (catalog_items(db,data.subject,data.grade,None,None,0,internal=True,scope=data.scope) or []) if r["id"]==data.knowledge_item_id),None)
    if not row:raise HTTPException(404,"Material unavailable")
    if count(db,cards,cards.c.deck_id==did)>=500:raise HTTPException(409,"Card limit reached")
    year=row["attributes"].get("year")
    back=(str(abs(year))+" год"+(" до н. э." if year<0 else "")) if row["type"]=="event" and type(year) is int else row["description"]
    vals=clean(CardInput(front=row["title"],back=back,explanation=row["description"]))
    cid=uuid4();db.execute(insert(cards).values(id=cid,deck_id=did,revision=1,**vals));db.commit();no_cache(response);return {"id":cid}
def round_row(db,uid,did,rid):
    owner(db,uid,did)
    r=db.execute(select(rounds).where(rounds.c.id==rid,rounds.c.deck_id==did,rounds.c.owner_id==uid)).mappings().one_or_none()
    if not r:raise HTTPException(404,"Round not found")
    return r
def round_view(r):
    qs=r["questions"];answers=r["answers"];done=r["status"]=="completed"
    def public(q):return {k:q[k] for k in ("id","prompt","options")}
    def feedback(q):return {**public(q),"selected_index":answers[q["id"]],"correct_index":q["correct_index"],"explanation":q["explanation"],"correct":answers[q["id"]]==q["correct_index"]}
    current=next((q for q in qs if q["id"] not in answers),None)
    last=next((q for q in reversed(qs) if q["id"] in answers),None)
    correct=sum(answers.get(q["id"])==q["correct_index"] for q in qs)
    return {"id":r["id"],"mode":r["mode"],"status":r["status"],"version":r["version"],"answered":len(answers),"total":len(qs),"question":public(current) if current and r["status"]=="active" else None,"feedback":feedback(last) if last and r["mode"]=="training" else None,"result":[feedback(q) for q in qs] if done else None,"score":(5 if correct>=9 else 4 if correct>=7 else 3 if correct>=5 else 2) if done and r["mode"]=="exam" else None}
@router.get("/personal/decks/{did}/rounds")
def round_list(did:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;owner(db,uid,did);no_cache(response)
    return [round_view(r) for r in db.execute(select(rounds).where(rounds.c.owner_id==uid,rounds.c.deck_id==did).order_by(rounds.c.created_at.desc(),rounds.c.id).limit(20)).mappings()]
@router.post("/personal/decks/{did}/rounds")
def round_start(did:UUID,data:RoundStart,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);owner(db,uid,did)
    old=db.execute(select(rounds).where(rounds.c.owner_id==uid,rounds.c.deck_id==did,rounds.c.mode==data.mode,rounds.c.status=="active")).mappings().first()
    if old:no_cache(response);return round_view(old)
    rng=SystemRandom();rows=list_cards(db,did);eligible=[r for r in rows if len(r["options"])==3]
    rng.shuffle(eligible);qs=[];used=set()
    for r in eligible:
        key=" ".join(r["front"].casefold().split())
        if key in used:continue
        # Conflicting prompts are never selected.
        if len({" ".join(x["back"].casefold().split()) for x in rows if " ".join(x["front"].casefold().split())==key})!=1:continue
        options=[r["back"],*r["options"]];rng.shuffle(options)
        qs.append(dict(id=str(uuid4()),prompt=r["front"],options=options,correct_index=options.index(r["back"]),explanation=r["explanation"]));used.add(key)
        if data.mode=="exam" and len(qs)==10:break
    if not qs or data.mode=="exam" and len(qs)!=10:raise HTTPException(409,"Not enough distinct cards with three incorrect options")
    rid=uuid4();db.execute(insert(rounds).values(id=rid,owner_id=uid,deck_id=did,mode=data.mode,status="active",questions=qs,answers={},version=0))
    r=round_row(db,uid,did,rid);db.commit();no_cache(response);return round_view(r)
@router.get("/personal/decks/{did}/rounds/{rid}")
def round_get(did:UUID,rid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;no_cache(response);return round_view(round_row(db,uid,did,rid))
@router.post("/personal/decks/{did}/rounds/{rid}/answer")
def round_answer(did:UUID,rid:UUID,data:RoundAnswer,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);r=round_row(db,uid,did,rid);answers=dict(r["answers"]);key=str(data.question_id)
    if key in answers:
        if answers[key]!=data.selected_index:raise HTTPException(409,"Answer already recorded")
        no_cache(response);return round_view(r)
    current=next((q for q in r["questions"] if q["id"] not in answers),None)
    if r["status"]!="active" or r["version"]!=data.version or not current or current["id"]!=key:raise HTTPException(409,"Round changed")
    answers[key]=data.selected_index
    db.execute(update(rounds).where(rounds.c.id==rid).values(answers=answers,version=r["version"]+1,status="completed" if len(answers)==len(r["questions"]) else "active"))
    r=round_row(db,uid,did,rid);db.commit();no_cache(response);return round_view(r)
@router.post("/personal/decks/{did}/rounds/{rid}/abandon")
def round_abandon(did:UUID,rid:UUID,request:Request,response:Response,db=Depends(database)):
    uid=require_account(request,db).id;lock(db);r=round_row(db,uid,did,rid)
    if r["status"]=="active":db.execute(update(rounds).where(rounds.c.id==rid).values(status="abandoned",version=r["version"]+1))
    r=round_row(db,uid,did,rid);db.commit();no_cache(response);return round_view(r)

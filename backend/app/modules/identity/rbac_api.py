"""RBAC administration is reserved to the immutable system administrator role."""
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from pydantic import BaseModel,Field
from sqlalchemy import select,delete,text,update,func,or_
from sqlalchemy.dialects.postgresql import insert
from app.modules.identity.api import local_enabled,require_account,database
from app.modules.identity.models import Account,Session
from datetime import datetime,UTC,timedelta
from app.modules.users.models import Profile
from app.modules.identity.models import ExternalIdentity, PasswordCredential
from app.modules.learning.models import history as review_history
from app.modules.assessment.models import attempts, sessions as assessment_sessions
from typing import Literal
from app.modules.identity.roles import definitions,roles,audit,PERMISSIONS,is_admin,account_roles,log_action,has_permission

router=APIRouter(prefix="/api/v1/admin",dependencies=[Depends(local_enabled)])
class RoleInput(BaseModel):
    code:Annotated[str,Field(pattern=r"^[a-z][a-z0-9_]{1,31}$")]
    name:Annotated[str,Field(min_length=1,max_length=100)]
    permissions:Annotated[list[str],Field(max_length=32)]
class Assignment(BaseModel):
    email:Annotated[str,Field(min_length=3,max_length=254)]
    roles:Annotated[list[str],Field(max_length=32)]

def root(request,db,write=False):
    actor=require_account(request,db)
    if write:
        db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    if not is_admin(db,actor.id):
        raise HTTPException(403,"System administrator required")
    return actor

def serialize(row):
    return {k:str(v) if isinstance(v,UUID) else v.isoformat() if hasattr(v,"isoformat") else v for k,v in row.items()}

@router.get("/rbac")
def config(request:Request,response:Response,db=Depends(database)):
    root(request,db)
    response.headers["Cache-Control"]="no-store"
    rows=[dict(r) for r in db.execute(select(definitions).order_by(definitions.c.code)).mappings()]
    for r in rows:
        if r["code"]=="admin":r["permissions"]=list(PERMISSIONS)
    return {"permissions":PERMISSIONS,"roles":rows}

@router.put("/rbac/roles/{code}")
def save_role(code:str,data:RoleInput,request:Request,response:Response,db=Depends(database)):
    actor=root(request,db,True)
    if code!=data.code or code in {"admin","user"} or not data.name.strip():
        raise HTTPException(422,"Reserved or invalid role")
    perms=sorted(set(data.permissions))
    if set(perms)-set(PERMISSIONS) or ("content.publish" in perms and "content.import" not in perms) or ("reports.resolve" in perms and "reports.view" not in perms):
        raise HTTPException(422,"Unknown permission or missing prerequisite")
    old=db.execute(select(definitions).where(definitions.c.code==code)).mappings().one_or_none()
    values=dict(code=code,name=data.name.strip(),permissions=perms,system=bool(old and old["system"]))
    db.execute(insert(definitions).values(**values).on_conflict_do_update(index_elements=[definitions.c.code],set_={"name":values["name"],"permissions":perms}))
    log_action(db,actor.id,"rbac.role.save",code,{"before":dict(old) if old else None,"after":values})
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return values

@router.get("/rbac/account")
def account(email:Annotated[str,Query(min_length=3,max_length=254)],request:Request,response:Response,db=Depends(database)):
    root(request,db)
    target=db.scalar(select(Account).where(Account.email==email.strip().lower()))
    if not target:raise HTTPException(404,"Account not found")
    response.headers["Cache-Control"]="no-store"
    return {"email":target.email,"status":target.status,"roles":account_roles(db,target.id)}

@router.put("/rbac/account")
def assign(data:Assignment,request:Request,response:Response,db=Depends(database)):
    actor=root(request,db,True)
    target=db.scalar(select(Account).where(Account.email==data.email.strip().lower()).with_for_update())
    if not target or target.status!="active" or not target.email_verified_at:
        raise HTTPException(422,"Verified active account required")
    before=account_roles(db,target.id)
    new=sorted(set(data.roles))
    known=set(db.scalars(select(definitions.c.code)))
    if set(new)-known:raise HTTPException(422,"Unknown role")
    # Root provisioning/revocation remains an out-of-band operation.
    if ("admin" in before)!=("admin" in new):
        raise HTTPException(403,"System administrator changes require CLI")
    db.execute(delete(roles).where(roles.c.account_id==target.id,roles.c.role!="admin"))
    for role in new:
        if role!="admin":db.execute(insert(roles).values(account_id=target.id,role=role))
    log_action(db,actor.id,"rbac.account.assign",target.id,{"before":before,"after":new})
    db.commit()
    response.headers["Cache-Control"]="no-store"
    return {"email":target.email,"status":target.status,"roles":new}

@router.get("/rbac/audit")
def journal(request:Request,response:Response,offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    actor=require_account(request,db)
    if not has_permission(db,actor.id,"audit.view"):raise HTTPException(403,"Permission required")
    response.headers["Cache-Control"]="no-store"
    return [serialize(r) for r in db.execute(select(audit).order_by(audit.c.created_at.desc(),audit.c.id).offset(offset).limit(50)).mappings()]

class AccountAction(BaseModel):
    action:Literal["block","unblock","revoke_sessions"]

@router.get("/accounts")
def accounts(request:Request,response:Response,search:Annotated[str,Query(max_length=120)]="",offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    root(request,db)
    q=select(Account).where(Account.status!="deleted")
    if search.strip():q=q.where(Account.email.icontains(search.strip(),autoescape=True))
    response.headers["Cache-Control"]="no-store"
    return [{"id":str(x.id),"email":x.email,"status":x.status,"roles":account_roles(db,x.id)} for x in db.scalars(q.order_by(Account.email,Account.id).offset(offset).limit(50))]

@router.get("/accounts/statistics")
def account_statistics(request:Request,response:Response,db=Depends(database)):
    root(request,db)
    response.headers["Cache-Control"]="no-store"
    now=datetime.now(UTC)
    q=select(
        func.count().label("total"),
        func.count().filter(Account.status=="active").label("active"),
        func.count().filter(Account.status=="pending").label("pending"),
        func.count().filter(Account.status=="blocked").label("blocked"),
        func.count().filter(Account.email_verified_at.is_not(None)).label("verified"),
        func.count().filter(Account.created_at>=now-timedelta(days=1)).label("new_24h"),
        func.count().filter(Account.created_at>=now-timedelta(days=7)).label("new_7d"),
        func.count().filter(Account.created_at>=now-timedelta(days=30)).label("new_30d"),
        func.count().filter(Account.last_login_at>=now-timedelta(days=7)).label("login_7d"),
        func.count().filter(Account.last_login_at>=now-timedelta(days=30)).label("login_30d"),
    ).where(Account.status!="deleted")
    result=dict(db.execute(q).mappings().one())
    result["vk_linked"]=db.scalar(select(func.count()).select_from(ExternalIdentity).join(Account,Account.id==ExternalIdentity.account_id).where(ExternalIdentity.provider=="vk",Account.status!="deleted"))
    result["with_live_session"]=db.scalar(select(func.count(func.distinct(Session.account_id))).join(Account,Account.id==Session.account_id).where(Account.status=="active",Session.revoked_at.is_(None),Session.expires_at>now))
    learners=select(review_history.c.user_id.label("uid")).where(review_history.c.reviewed_at>=now-timedelta(days=7)).union(select(attempts.c.user_id.label("uid")).where(attempts.c.answered_at>=now-timedelta(days=7))).subquery()
    result["learning_7d"]=db.scalar(select(func.count()).select_from(learners).join(Account,Account.id==learners.c.uid).where(Account.status!="deleted"))
    result["grades"]=[{"grade":grade,"count":count} for grade,count in db.execute(select(Profile.current_grade,func.count()).join(Account,Account.id==Profile.account_id).where(Account.status!="deleted").group_by(Profile.current_grade).order_by(Profile.current_grade))]
    result["sampled_at"]=now
    return result


@router.get("/accounts/directory")
def account_directory(request:Request,response:Response,search:Annotated[str,Query(max_length=120)]="",status:Literal["all","active","pending","blocked"]="all",grade:Annotated[int|None,Query(ge=5,le=11)]=None,offset:Annotated[int,Query(ge=0,le=100000)]=0,db=Depends(database)):
    root(request,db)
    response.headers["Cache-Control"]="no-store"
    filters=[Account.status!="deleted"]
    if search.strip():
        filters.append(or_(Account.email.icontains(search.strip(),autoescape=True),Profile.display_name.icontains(search.strip(),autoescape=True)))
    if status!="all":
        filters.append(Account.status==status)
    if grade is not None:
        filters.append(Profile.current_grade==grade)
    base=select(Account,Profile).outerjoin(Profile,Profile.account_id==Account.id).where(*filters)
    total=db.scalar(select(func.count()).select_from(base.subquery()))
    records=list(db.execute(base.order_by(Account.created_at.desc(),Account.id).offset(offset).limit(50)))
    ids=[a.id for a,_ in records]
    assigned={uid:[] for uid in ids}
    for uid,role in db.execute(select(roles.c.account_id,roles.c.role).where(roles.c.account_id.in_(ids))):
        assigned[uid].append(role)
    providers={uid:[] for uid in ids}
    for uid,provider in db.execute(select(ExternalIdentity.account_id,ExternalIdentity.provider).where(ExternalIdentity.account_id.in_(ids))):
        providers[uid].append(provider)
    passwords=set(db.scalars(select(PasswordCredential.account_id).where(PasswordCredential.account_id.in_(ids))))
    reviewed=dict(db.execute(select(review_history.c.user_id,func.count()).where(review_history.c.user_id.in_(ids)).group_by(review_history.c.user_id)).all())
    answered=dict(db.execute(select(attempts.c.user_id,func.count()).where(attempts.c.user_id.in_(ids)).group_by(attempts.c.user_id)).all())
    exams=dict(db.execute(select(assessment_sessions.c.user_id,func.count()).where(assessment_sessions.c.user_id.in_(ids),assessment_sessions.c.mode=="exam",assessment_sessions.c.status=="completed").group_by(assessment_sessions.c.user_id)).all())
    now=datetime.now(UTC)
    live=dict(db.execute(select(Session.account_id,func.count()).where(Session.account_id.in_(ids),Session.revoked_at.is_(None),Session.expires_at>now).group_by(Session.account_id)).all())
    return {"total":total,"offset":offset,"limit":50,"rows":[
        {"id":str(a.id),"email":a.email,"status":a.status,"roles":sorted(assigned[a.id]),
         "display_name":profile.display_name if profile else None,"grade":profile.current_grade if profile else None,
         "created_at":a.created_at,"last_login_at":a.last_login_at,"verified":a.email_verified_at is not None,
         "providers":sorted(providers[a.id]+(["password"] if a.id in passwords else [])),
         "reviews":reviewed.get(a.id,0),"answers":answered.get(a.id,0),"completed_exams":exams.get(a.id,0),
         "live_sessions":live.get(a.id,0)} for a,profile in records]}


@router.put("/accounts/{uid}")
def manage_account(uid:UUID,data:AccountAction,request:Request,response:Response,db=Depends(database)):
    actor=root(request,db,True)
    target=db.get(Account,uid,with_for_update=True)
    if not target or target.status=="deleted":raise HTTPException(404,"Account not found")
    if uid==actor.id or is_admin(db,uid):raise HTTPException(403,"Protected administrator")
    before=target.status
    if data.action=="block":
        if before!="active":raise HTTPException(409,"Only active accounts can be blocked")
        target.status="blocked"
    elif data.action=="unblock":
        if before!="blocked" or not target.email_verified_at:raise HTTPException(409,"Only verified blocked accounts can be restored")
        target.status="active"
    if data.action in ("block","revoke_sessions"):
        db.execute(update(Session).where(Session.account_id==uid,Session.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC)))
    log_action(db,actor.id,"account."+data.action,uid,{"before":before,"after":target.status})
    db.commit();response.headers["Cache-Control"]="no-store"
    return {"status":target.status}

@router.delete("/rbac/roles/{code}")
def remove_role(code:str,request:Request,response:Response,db=Depends(database)):
    actor=root(request,db,True)
    row=db.execute(select(definitions).where(definitions.c.code==code)).mappings().one_or_none()
    if not row:raise HTTPException(404,"Role not found")
    if row["system"] or code in ("admin","moderator"):raise HTTPException(403,"Protected role")
    if db.scalar(select(roles.c.role).where(roles.c.role==code).limit(1)) is not None:raise HTTPException(409,"Role is assigned")
    db.execute(delete(definitions).where(definitions.c.code==code))
    log_action(db,actor.id,"rbac.role.delete",code,{"before":dict(row)})
    db.commit();response.headers["Cache-Control"]="no-store"
    return {"deleted":True}

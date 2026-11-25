"""RBAC administration is reserved to the immutable system administrator role."""
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from pydantic import BaseModel,Field
from sqlalchemy import select,delete,text,update
from sqlalchemy.dialects.postgresql import insert
from app.modules.identity.api import local_enabled,require_account,database
from app.modules.identity.models import Account,Session
from datetime import datetime,UTC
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

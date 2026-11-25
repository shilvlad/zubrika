import argparse
from sqlalchemy import Table,Column,Uuid,String,ForeignKey,DateTime,Boolean,Text,func,select,delete,text
from sqlalchemy.dialects.postgresql import JSONB
from uuid import uuid4
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.db import Base,make_engine
from app.modules.identity.models import Account

PERMISSIONS={
    "content.import":"Проверка и импорт материалов",
    "content.publish":"Публикация и изменение опубликованного контента",
    "reports.view":"Просмотр жалоб",
    "reports.resolve":"Обработка жалоб",
    "system.monitor":"Технический мониторинг",
    "community.moderate":"Модерация наборов сообщества",
    "audit.view":"Просмотр журнала действий",
}
MODERATOR=["content.import","content.publish","reports.view","reports.resolve"]
definitions=Table("role_definitions",Base.metadata,
    Column("code",String(32),primary_key=True),Column("name",String(100),nullable=False),
    Column("permissions",JSONB,nullable=False),Column("system",Boolean,nullable=False),
    schema="identity")
audit=Table("role_audit",Base.metadata,Column("id",Uuid,primary_key=True,default=uuid4),
    Column("actor_id",Uuid),Column("action",String(64),nullable=False),
    Column("target",String(254),nullable=False),Column("details",JSONB,nullable=False),
    Column("created_at",DateTime(timezone=True),nullable=False,server_default=func.now()),schema="identity")

roles=Table("account_roles",Base.metadata,Column("account_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
    Column("role",String(32),ForeignKey("identity.role_definitions.code"),primary_key=True),schema="identity")

def is_admin(db,account_id):
    return db.scalar(select(roles.c.role).where(roles.c.account_id==account_id,roles.c.role=="admin"))=="admin"

def account_roles(db,account_id):
    return sorted(db.scalars(select(roles.c.role).where(roles.c.account_id==account_id)))

def permissions(db,account_id):
    assigned=account_roles(db,account_id)
    if "admin" in assigned:
        return sorted(PERMISSIONS)
    result=set()
    for values in db.scalars(select(definitions.c.permissions).where(definitions.c.code.in_(assigned))):
        result.update(p for p in values if p in PERMISSIONS)
    return sorted(result)

def has_permission(db,account_id,permission):
    return permission in permissions(db,account_id)

def log_action(db,actor,action,target,details):
    db.execute(insert(audit).values(id=uuid4(),actor_id=actor,action=action,target=str(target),details=details))

def set_admin(db,email,grant):
    db.execute(text("SELECT pg_advisory_xact_lock(73501, 2)"))
    account=db.scalar(select(Account).where(Account.email==email.strip().lower()).with_for_update())
    if not account:
        raise ValueError("Account not found; register first")
    if grant:
        if account.status!="active" or not account.email_verified_at:
            raise ValueError("Only verified active accounts can receive admin access")
        db.execute(insert(roles).values(account_id=account.id,role="admin").on_conflict_do_nothing())
    else:
        db.execute(delete(roles).where(roles.c.account_id==account.id,roles.c.role=="admin"))

    log_action(db,None,"cli.admin.grant" if grant else "cli.admin.revoke",account.id,{})

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["grant","revoke"])
    p.add_argument("email")
    args=p.parse_args()
    with Session(make_engine()) as db:
        try:
            set_admin(db,args.email,args.action=="grant")
            db.commit()
        except ValueError as exc:
            p.exit(1,str(exc)+"\n")
    print("Administrator role updated")

if __name__=="__main__":
    main()

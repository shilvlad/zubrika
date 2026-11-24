import argparse
from sqlalchemy import Table,Column,Uuid,String,ForeignKey,CheckConstraint,select,delete,text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.db import Base,make_engine
from app.modules.identity.models import Account

roles=Table("account_roles",Base.metadata,Column("account_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
    Column("role",String(32),primary_key=True),CheckConstraint("role = 'admin'",name="ck_admin_role"),schema="identity")

def is_admin(db,account_id):
    return db.scalar(select(roles.c.role).where(roles.c.account_id==account_id,roles.c.role=="admin"))=="admin"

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
        db.execute(delete(roles).where(roles.c.account_id==account.id))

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

"""Daily bounded retention cleanup. Run only against the intended database."""
from datetime import UTC, datetime, timedelta
from sqlalchemy import select, delete, text
from app.db import make_engine
from sqlalchemy.orm import Session as DB
from app.modules.identity.models import Account, Session, OneTimeToken, OAuthAttempt, OAuthEnrollment
from app.modules.identity.roles import roles
from app.modules.identity.erasure import erase, lock_account, replay_erasures

def cleanup(db, now):
    db.execute(text('SELECT pg_advisory_xact_lock(73501,2)'))
    counts={'replayed_erasures': replay_erasures(db)}
    for model, condition in [
        (OAuthAttempt, OAuthAttempt.expires_at <= now),
        (OAuthEnrollment, OAuthEnrollment.expires_at <= now),
        (OneTimeToken, (OneTimeToken.expires_at <= now) | OneTimeToken.used_at.is_not(None)),
        (Session, (Session.expires_at <= now) | Session.revoked_at.is_not(None))]:
        counts[model.__tablename__]=db.execute(delete(model).where(condition)).rowcount
    cutoff=now-timedelta(days=7)
    ids=list(db.scalars(select(Account.id).where(Account.status=="pending",Account.created_at<=cutoff).order_by(Account.created_at).limit(100)))
    counts["pending_accounts"]=0
    for uid in ids:
        account=lock_account(db,uid)
        if account and account.status=="pending" and account.created_at<=cutoff and not account.email_verified_at and not db.scalar(select(roles.c.role).where(roles.c.account_id==uid).limit(1)):
            erase(db,account)
            counts["pending_accounts"]+=1
    return counts

def main():
    engine=make_engine()
    try:
        with DB(engine) as db:
            counts=cleanup(db,datetime.now(UTC))
            db.commit()
            print(counts)
    finally:
        engine.dispose()

if __name__=="__main__":
    main()

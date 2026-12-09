"""Verified-email self-service account erasure, including VK-only accounts."""
import os
from datetime import UTC, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, delete, update, text
from app.modules.identity.api import COOKIE, database, local_enabled, require_account, Verification
from app.modules.identity.models import Account, OneTimeToken, Session, ExternalIdentity, OAuthAttempt, OAuthEnrollment
from app.modules.identity.roles import roles, audit
from app.modules.identity.security import new_token, token_hash
from app.modules.identity import erasure_ledger
from app.modules.identity.mail import send_token, MailUnavailable
from app.modules.users.models import Profile, Settings
from app.modules.learning.models import progress, history
from app.modules.management.import_web import jobs

router = APIRouter(prefix="/api/v1", dependencies=[Depends(local_enabled)])
PURPOSE = "delete_account"
LIFETIME = timedelta(minutes=15)

def lock_account(db, uid):
    # Same lock order as RBAC writes; privileged accounts require operator-assisted erasure.
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    return db.scalar(select(Account).where(Account.id == uid).with_for_update().execution_options(populate_existing=True))

def eligible(db, account):
    if not account or account.status != "active" or not account.email_verified_at or not account.email:
        raise HTTPException(401, "Authentication required")
    if db.scalar(select(roles.c.role).where(roles.c.account_id == account.id, roles.c.role != "user").limit(1)):
        raise HTTPException(403, "Privileged account: contact operator")

@router.post("/profile/delete/request", status_code=202)
def request_deletion(request: Request, response: Response, db=Depends(database)):
    actor = require_account(request, db)
    account = lock_account(db, actor.id)
    eligible(db, account)
    now = datetime.now(UTC)
    latest = db.scalar(select(OneTimeToken).where(OneTimeToken.account_id == account.id,
        OneTimeToken.purpose == PURPOSE).order_by(OneTimeToken.expires_at.desc()).limit(1))
    if latest and latest.expires_at - LIFETIME > now - timedelta(minutes=2):
        raise HTTPException(429, "Try again later")
    db.execute(delete(OneTimeToken).where(OneTimeToken.account_id == account.id, OneTimeToken.purpose == PURPOSE))
    token = new_token()
    db.add(OneTimeToken(token_hash=token_hash(token), account_id=account.id, purpose=PURPOSE, expires_at=now+LIFETIME))
    if os.getenv("APP_ENV") == "prod":
        try:
            send_token(account.email, token, PURPOSE)
        except MailUnavailable:
            db.rollback()
            raise HTTPException(503, "Email temporarily unavailable") from None
    db.commit()
    return {"accepted": True} if os.getenv("APP_ENV") == "prod" else {"accepted": True, "test_deletion_token": token}

def erase(db, account, *, record=True):
    uid = account.id
    if record:
        erasure_ledger.record(uid)
    hashes = select(Session.token_hash).where(Session.account_id == uid)
    db.execute(delete(OAuthAttempt).where(OAuthAttempt.session_hash.in_(hashes)))
    for provider, subject in db.execute(select(ExternalIdentity.provider, ExternalIdentity.subject).where(ExternalIdentity.account_id == uid)):
        db.execute(delete(OAuthEnrollment).where(OAuthEnrollment.provider == provider, OAuthEnrollment.subject == subject))
    # Non-FK legacy tables and operator audit rows.
    for table, column in [(progress,progress.c.user_id),(history,history.c.user_id),
                          (Profile.__table__,Profile.account_id),(Settings.__table__,Settings.account_id)]:
        db.execute(delete(table).where(column == uid))
    # Preserve official import results, remove direct actor reference by deleting personal job records.
    db.execute(delete(jobs).where(jobs.c.initiated_by == uid))
    db.execute(delete(audit).where((audit.c.actor_id == uid) | (audit.c.target == str(uid)) | (audit.c.target == account.email)))
    # All account FK cascades remove sessions, credentials, roles, assessments, decks, likes, flags, plans.
    db.delete(account)
    db.flush()

def replay_erasures(db):
    db.execute(text("SELECT pg_advisory_xact_lock(73501,2)"))
    erasure_ledger.reconcile()
    ids = erasure_ledger.read_ids()
    count = 0
    for uid in sorted(ids):
        account = db.get(Account, uid, with_for_update=True)
        if account:
            erase(db, account, record=False)
            count += 1
    return count

@router.post("/profile/delete/confirm")
def confirm_deletion(data: Verification, request: Request, response: Response, db=Depends(database)):
    actor = require_account(request, db)
    account = lock_account(db, actor.id)
    eligible(db, account)
    entry = db.get(OneTimeToken, token_hash(data.token), with_for_update=True)
    if not entry or entry.account_id != account.id or entry.purpose != PURPOSE or entry.used_at or entry.expires_at <= datetime.now(UTC):
        raise HTTPException(400, "Invalid or expired token")
    erase(db, account)
    db.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=os.getenv("APP_ENV") in {"dev","prod"}, samesite="strict")
    return {"deleted": True}

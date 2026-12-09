from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession
from app.modules.identity.models import Account, PasswordCredential, Session, OneTimeToken
from app.modules.identity.roles import is_admin,account_roles,permissions
from app.modules.identity.security import hash_password, verify_password, new_token, token_hash
from app.modules.users.service import create_profile, get_profile
from functools import lru_cache
from app.modules.identity import erasure_ledger

@lru_cache(maxsize=1)
def dummy_hash():
    return hash_password(new_token())


def register(db: DbSession, email: str, password: str, name: str, grade: int) -> str:
    account = Account(id=uuid4(), email=email, status="pending")
    db.add(account)
    db.flush()
    db.add(PasswordCredential(account_id=account.id, password_hash=hash_password(password)))
    create_profile(db, account.id, name, grade)
    token = new_token()
    db.add(OneTimeToken(token_hash=token_hash(token), account_id=account.id, purpose="verify_email",
                        expires_at=datetime.now(UTC) + timedelta(hours=24)))
    return token


def verify_email(db: DbSession, token: str) -> bool:
    entry = db.get(OneTimeToken, token_hash(token))
    now = datetime.now(UTC)
    if not entry or entry.purpose != "verify_email" or entry.used_at or entry.expires_at <= now:
        return False
    account = db.get(Account, entry.account_id, with_for_update=True)
    db.refresh(entry, with_for_update=True)
    if not account or account.status != "pending" or erasure_ledger.denied(account.id) or entry.used_at or entry.expires_at <= now:
        return False
    entry.used_at = now
    account.email_verified_at = now
    account.status = "active"
    return True


LOGIN_FAILURE_LIMIT = 10
LOGIN_WINDOW = timedelta(minutes=10)


def login(db: DbSession, email: str, password: str) -> str | None:
    account = db.scalar(select(Account).where(Account.email == email).with_for_update())
    now = datetime.now(UTC)
    credential = db.get(PasswordCredential, account.id) if account else None
    eligible = bool(account and credential and account.status == "active" and account.email_verified_at and not erasure_ledger.denied(account.id))
    if eligible:
        if account.login_window_at is None or now - account.login_window_at >= LOGIN_WINDOW:
            account.login_window_at = now
            account.failed_logins = 0
        if account.failed_logins >= LOGIN_FAILURE_LIMIT:
            # Fixed window: repeated attempts cannot prolong the lockout.
            return None
    valid = verify_password(credential.password_hash if credential else dummy_hash(), password)
    if not eligible or not valid:
        if eligible:
            account.failed_logins += 1
        return None
    account.failed_logins = 0
    account.login_window_at = None
    token = new_token()
    db.add(Session(token_hash=token_hash(token), account_id=account.id, expires_at=now + timedelta(days=7)))
    account.last_login_at = now
    return token


def current_account(db: DbSession, token: str | None):
    if not token:
        return None
    session = db.get(Session, token_hash(token))
    if not session or session.revoked_at or session.expires_at <= datetime.now(UTC):
        return None
    account = db.get(Account, session.account_id)
    if not account or account.status != "active" or not account.email_verified_at or erasure_ledger.denied(account.id):
        return None
    return account


def logout(db: DbSession, token: str | None):
    if token:
        session = db.get(Session, token_hash(token))
        if session:
            session.revoked_at = datetime.now(UTC)


def profile_data(db: DbSession, account: Account) -> dict:
    profile, settings = get_profile(db, account.id)
    return {"email": account.email, "display_name": profile.display_name, "current_grade": profile.current_grade,
            "theme": settings.theme, "timezone": settings.timezone, "daily_review_limit": settings.daily_review_limit or 20, "require_card_rating": settings.require_card_rating, "honor_exclusions":settings.honor_exclusions, "is_admin": is_admin(db, account.id), "roles":account_roles(db,account.id), "permissions":permissions(db,account.id)}


def issue_email_token(db: DbSession, email: str, purpose: str) -> str | None:
    account = db.scalar(select(Account).where(Account.email == email).with_for_update())
    if not account or account.status != ("pending" if purpose == "verify_email" else "active") or erasure_ledger.denied(account.id):
        return None
    now = datetime.now(UTC)
    lifetime = timedelta(hours=24) if purpose == "verify_email" else timedelta(minutes=30)
    latest = db.scalar(select(OneTimeToken).where(OneTimeToken.account_id == account.id,
        OneTimeToken.purpose == purpose).order_by(OneTimeToken.expires_at.desc()).limit(1))
    if latest and latest.expires_at - lifetime > now - timedelta(minutes=2):
        return None
    db.execute(update(OneTimeToken).where(OneTimeToken.account_id == account.id,
        OneTimeToken.purpose == purpose, OneTimeToken.used_at.is_(None)).values(used_at=now))
    token = new_token()
    db.add(OneTimeToken(token_hash=token_hash(token), account_id=account.id, purpose=purpose, expires_at=now+lifetime))
    return token


def reset_password(db: DbSession, token: str, password: str) -> bool:
    now = datetime.now(UTC)
    digest = token_hash(token)
    entry = db.get(OneTimeToken, digest)
    if not entry or entry.purpose != "reset_password":
        return False
    account = db.get(Account, entry.account_id, with_for_update=True)
    db.refresh(entry, with_for_update=True)
    if not account or account.status != "active" or erasure_ledger.denied(account.id) or entry.used_at or entry.expires_at <= now:
        return False
    credential = db.get(PasswordCredential, account.id)
    if not credential:
        return False
    credential.password_hash = hash_password(password)
    credential.password_changed_at = now
    account.failed_logins = 0
    account.login_window_at = None
    db.execute(update(OneTimeToken).where(OneTimeToken.account_id == account.id,
        OneTimeToken.purpose == "reset_password", OneTimeToken.used_at.is_(None)).values(used_at=now))
    db.execute(update(Session).where(Session.account_id == account.id, Session.revoked_at.is_(None)).values(revoked_at=now))
    return True

"""Server-side VK ID authorization-code flow. Never persist provider tokens."""
import base64
import hashlib
import hmac
import json
import os
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from urllib.request import Request as URLRequest, build_opener, HTTPRedirectHandler
from urllib.error import URLError
from uuid import uuid4

from email_validator import validate_email, EmailNotValidError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from app.modules.identity.api import COOKIE, database, local_enabled, require_account
from app.modules.identity.models import Account, ExternalIdentity, OAuthAttempt, Session, OneTimeToken
from app.modules.identity.security import new_token, token_hash
from app.modules.identity.mail import send_token, MailUnavailable
from app.modules.users.service import create_profile

router = APIRouter(prefix="/api/v1/auth/oauth/vk", dependencies=[Depends(local_enabled)])
FLOW = "__Host-zubrika_vk_flow"
CALLBACK = "/api/v1/auth/oauth/vk/callback"
VK = "https://id.vk.com"

def client_id():
    value = os.getenv("VK_CLIENT_ID", "")
    return value if os.getenv("APP_ENV") == "prod" and re.fullmatch(r"[0-9]{1,20}", value) else ""

def pkce(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")

def redirect_uri():
    return os.environ["AUTH_PROD_ORIGIN"] + CALLBACK

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class ProviderError(RuntimeError):
    pass

def provider_post(path, fields):
    if path not in {"/oauth2/auth", "/oauth2/user_info"}:
        raise ProviderError("Invalid endpoint")
    req = URLRequest(VK + path, data=urlencode(fields).encode(), headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, method="POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=5) as res:
            data = json.loads(res.read(65537))
        if not isinstance(data, dict) or data.get("error"):
            raise ProviderError("Provider rejected request")
        return data
    except (OSError, URLError, ValueError):
        raise ProviderError("Provider unavailable") from None

def exchange(code, device, state, verifier):
    token = provider_post("/oauth2/auth", dict(grant_type="authorization_code", client_id=client_id(), redirect_uri=redirect_uri(), code=code, device_id=device, state=state, code_verifier=verifier))
    if token.get("state") != state or not isinstance(token.get("access_token"), str) or not token["access_token"]:
        raise ProviderError("Invalid token response")
    info = provider_post("/oauth2/user_info", dict(client_id=client_id(), access_token=token["access_token"]))
    user = info.get("user")
    if not isinstance(user, dict):
        raise ProviderError("Invalid user response")
    subject = str(user.get("user_id", ""))
    if not re.fullmatch(r"[1-9][0-9]{0,30}", subject) or str(token.get("user_id", subject)) != subject:
        raise ProviderError("Invalid identity")
    email = user.get("email") or token.get("email")
    return subject, email

class Start(BaseModel):
    link: bool = False

@router.get("/config")
def config(request: Request, response: Response, db=Depends(database)):
    response.headers["Cache-Control"] = "no-store"
    from app.modules.identity.service import current_account
    account = current_account(db, request.cookies.get(COOKIE))
    linked = bool(account and db.scalar(select(ExternalIdentity).where(ExternalIdentity.provider=="vk", ExternalIdentity.account_id==account.id)))
    return {"enabled": bool(client_id()), "linked": linked}

@router.post("/start")
def start(data: Start, request: Request, response: Response, db=Depends(database)):
    if not client_id():
        raise HTTPException(404, "VK ID disabled")
    from app.modules.identity.service import current_account
    session_token = request.cookies.get(COOKIE)
    account = current_account(db, session_token)
    if data.link:
        require_account(request, db)
    elif account:
        raise HTTPException(409, "Already authenticated")
    state, verifier, browser = new_token(), new_token(), new_token()
    now = datetime.now(UTC)
    db.execute(delete(OAuthAttempt).where(OAuthAttempt.expires_at <= now))
    db.add(OAuthAttempt(state_hash=token_hash(state), browser_hash=token_hash(browser), verifier=verifier, session_hash=token_hash(session_token) if data.link else None, expires_at=now+timedelta(minutes=5)))
    db.commit()
    response.set_cookie(FLOW, browser, secure=True, httponly=True, samesite="lax", max_age=300, path="/")
    response.headers["Cache-Control"] = "no-store"
    params = dict(response_type="code", client_id=client_id(), redirect_uri=redirect_uri(), state=state, code_challenge=pkce(verifier), code_challenge_method="s256", scope="email")
    return {"url": VK + "/authorize?" + urlencode(params)}

def finish(result):
    response = RedirectResponse("/#vk=" + result, status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    response.delete_cookie(FLOW, path="/", secure=True, httponly=True, samesite="lax")
    return response

@router.get("/callback")
def callback(request: Request, db=Depends(database)):
    if not client_id():
        raise HTTPException(404, "VK ID disabled")
    q = request.query_params
    state, code, device = q.get("state",""), q.get("code",""), q.get("device_id","")
    browser = request.cookies.get(FLOW,"")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", state) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", browser):
        return finish("invalid")
    attempt = db.get(OAuthAttempt, token_hash(state), with_for_update=True)
    now = datetime.now(UTC)
    if not attempt or attempt.expires_at <= now or not hmac.compare_digest(attempt.browser_hash, token_hash(browser)):
        return finish("invalid")
    verifier, link_session = attempt.verifier, attempt.session_hash
    db.delete(attempt)
    db.commit()  # Consume before calling the external provider; no replay.
    if q.get("error") or not (0 < len(code) <= 4096 and 0 < len(device) <= 512):
        return finish("cancelled")
    try:
        subject, email = exchange(code, device, state, verifier)
    except ProviderError:
        return finish("provider")
    now = datetime.now(UTC)
    try:
        binding = db.get(ExternalIdentity, ("vk", subject))
        if link_session:
            session = db.get(Session, link_session, with_for_update=True)
            if not session or session.revoked_at or session.expires_at <= now:
                return finish("invalid")
            account = db.get(Account, session.account_id, with_for_update=True)
            if not account or account.status != "active" or not account.email_verified_at:
                return finish("invalid")
            if binding and binding.account_id != account.id:
                return finish("conflict")
            other = db.scalar(select(ExternalIdentity).where(ExternalIdentity.provider=="vk", ExternalIdentity.account_id==account.id))
            if other and other.subject != subject:
                return finish("conflict")
            if not binding:
                db.add(ExternalIdentity(provider="vk", subject=subject, account_id=account.id))
            db.commit()
            return finish("linked")
        if binding:
            account = db.get(Account, binding.account_id, with_for_update=True)
            if not account or account.status not in {"active","pending"}:
                return finish("invalid")
            if account.status != "active" or not account.email_verified_at:
                return finish("verify")
        else:
            # Email from provider is not proof of ownership. Require our own email verification.
            try:
                if not isinstance(email,str):
                    raise ValueError()
                email = validate_email(email, check_deliverability=False).normalized.lower()
            except (EmailNotValidError, ValueError):
                return finish("email")
            if db.scalar(select(Account).where(Account.email==email)):
                return finish("conflict")
            account = Account(id=uuid4(), email=email, status="pending")
            db.add(account)
            db.flush()
            create_profile(db, account.id, "Ученик", 7)
            db.add(ExternalIdentity(provider="vk", subject=subject, account_id=account.id))
            verification = new_token()
            db.add(OneTimeToken(token_hash=token_hash(verification), account_id=account.id, purpose="verify_email", expires_at=now+timedelta(hours=24)))
            send_token(email, verification, "verify_email")
            db.commit()
            return finish("verify")
        token = new_token()
        db.add(Session(token_hash=token_hash(token), account_id=account.id, expires_at=now+timedelta(days=7)))
        account.last_login_at=now
        db.commit()
        response=finish("success")
        response.set_cookie(COOKIE, token, httponly=True, secure=True, samesite="strict", max_age=7*86400, path="/")
        return response
    except (IntegrityError, MailUnavailable):
        db.rollback()
        return finish("conflict")

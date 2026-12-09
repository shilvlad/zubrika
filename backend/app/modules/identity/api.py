"""Test authentication; remote DEV requires the private HTTPS edge."""
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy.exc import IntegrityError
from app.db import make_engine, make_session_factory
from app.modules.identity import service
from app.modules.identity.mail import send_token, MailUnavailable
from urllib.parse import urlsplit
from app.modules.users.service import get_profile

router = APIRouter(prefix="/api/v1")
COOKIE = "zubrika_session"
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Grade = Annotated[int, Field(ge=5, le=11, strict=True)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Token = Annotated[str, StringConstraints(min_length=43, max_length=43)]


class Registration(BaseModel):
    email: EmailStr
    password: Password
    display_name: Name = 'Ученик'
    current_grade: Grade = 7


class Login(BaseModel):
    email: EmailStr
    password: Password


class Verification(BaseModel):
    token: Token


class ProfileUpdate(BaseModel):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    current_grade: Grade
    theme: Literal["light", "dark", "system"]
    timezone: Annotated[str, Field(min_length=1,max_length=64)] | None = None
    daily_review_limit: Annotated[int, Field(ge=5,le=100,strict=True)] | None = None
    honor_exclusions: Annotated[bool, Field(strict=True)] | None = None
    require_card_rating: Annotated[bool, Field(strict=True)] | None = None


@lru_cache(maxsize=1)
def session_factory():
    return make_session_factory(make_engine())


def database():
    with session_factory()() as db:
        yield db


def local_enabled(request: Request):
    # Local or explicitly enabled private HTTPS DEV. Verify origin on every mutation.
    origin = os.getenv("AUTH_LOCAL_ORIGIN", "")
    environment = os.getenv("APP_ENV")
    if environment == "dev" and os.getenv("AUTH_DEV_TEST") == "true":
        origin = os.getenv("AUTH_DEV_ORIGIN", "")
        if not origin.startswith("https://") or request.headers.get("x-forwarded-proto") != "https" or request.headers.get("x-zubrika-dev-gate") != "verified":
            raise HTTPException(403, "HTTPS required")
    elif environment == "prod":
        origin = os.getenv("AUTH_PROD_ORIGIN", "")
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or request.headers.get("x-forwarded-proto") != "https"
                or request.headers.get("x-zubrika-prod-gate") != "verified"
                or os.getenv("AUTH_DEV_TEST") == "true"):
            raise HTTPException(403, "HTTPS required")
    elif environment != "local" or origin not in {"http://127.0.0.1:8080", "http://localhost:8080", "http://127.0.0.1:18080"}:
        raise HTTPException(403, "Authentication is disabled")
    if request.headers.get("host") != origin.split("://", 1)[1]:
        raise HTTPException(403, "Invalid host")
    if request.method != "GET" and request.headers.get("origin") != origin:
        raise HTTPException(403, "Invalid origin")


@router.get("/auth/config")
def config(request: Request):
    try:
        local_enabled(request)
    except HTTPException:
        return {"enabled": False}
    return {"enabled": True, "test_email": os.getenv("APP_ENV") != "prod"}


def require_account(request: Request, db):
    account = service.current_account(db, request.cookies.get(COOKIE))
    if not account:
        raise HTTPException(401, "Authentication required")
    return account


@router.post("/auth/register", status_code=201, dependencies=[Depends(local_enabled)])
def register(data: Registration, response: Response, db=Depends(database)):
    # Test-only delivery. Remote mode additionally requires HTTPS and edge authentication.
    if os.getenv("APP_ENV") == "dev" and not str(data.email).lower().endswith("@example.com"):
        raise HTTPException(422, "DEV accepts only synthetic example.com addresses")
    response.headers["Cache-Control"] = "no-store"
    try:
        token = service.register(db, str(data.email).lower(), data.password, 'Ученик', 7)
        if os.getenv("APP_ENV") == "prod":
            send_token(str(data.email).lower(), token, "verify_email")
        db.commit()
    except MailUnavailable:
        db.rollback()
        if os.getenv("APP_ENV") == "prod":
            return {"accepted": True}
        raise HTTPException(503, "Email temporarily unavailable") from None
    except IntegrityError:
        db.rollback()
        if os.getenv("APP_ENV") == "prod":
            return {"accepted": True}
        raise HTTPException(409, "Account already exists") from None
    return {"accepted": True} if os.getenv("APP_ENV") == "prod" else {"test_verification_token": token}


@router.post("/auth/verify", dependencies=[Depends(local_enabled)])
def verify(data: Verification, db=Depends(database)):
    if not service.verify_email(db, data.token):
        raise HTTPException(400, "Invalid or expired token")
    db.commit()
    return {"verified": True}


@router.post("/auth/login", dependencies=[Depends(local_enabled)])
def login(data: Login, response: Response, db=Depends(database)):
    token = service.login(db, str(data.email).lower(), data.password)
    # Persist failed-attempt accounting before returning a generic denial.
    db.commit()
    if not token:
        raise HTTPException(401, "Invalid credentials or unverified email", headers={"Cache-Control": "no-store"})
    response.set_cookie(COOKIE, token, httponly=True, secure=os.getenv("APP_ENV") in {"dev", "prod"}, samesite="strict", max_age=7 * 86400, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"authenticated": True}


@router.post("/auth/logout", dependencies=[Depends(local_enabled)])
def logout(request: Request, response: Response, db=Depends(database)):
    service.logout(db, request.cookies.get(COOKIE))
    db.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=os.getenv("APP_ENV") in {"dev", "prod"}, samesite="strict")
    return {"authenticated": False}


@router.get("/profile", dependencies=[Depends(local_enabled)])
def profile(request: Request, response: Response, db=Depends(database)):
    response.headers["Cache-Control"] = "no-store"
    return service.profile_data(db, require_account(request, db))


@router.put("/profile", dependencies=[Depends(local_enabled)])
def update_profile(data: ProfileUpdate, request: Request, response: Response, db=Depends(database)):
    account = require_account(request, db)
    profile, settings = get_profile(db, account.id)
    profile.display_name = data.display_name or 'Ученик'
    profile.current_grade = data.current_grade
    settings.theme = data.theme
    if data.timezone is not None:
        try:
            ZoneInfo(data.timezone)
        except (ZoneInfoNotFoundError,ValueError):
            raise HTTPException(422,"Invalid timezone") from None
        settings.timezone = data.timezone
    if data.daily_review_limit is not None:
        settings.daily_review_limit = data.daily_review_limit
    if data.honor_exclusions is not None:
        settings.honor_exclusions = data.honor_exclusions
    if data.require_card_rating is not None:
        settings.require_card_rating = data.require_card_rating
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return service.profile_data(db, account)

class EmailRequest(BaseModel):
    email: EmailStr

class ResetPassword(BaseModel):
    token: Token
    password: Password

@router.post("/auth/resend", status_code=202, dependencies=[Depends(local_enabled)])
@router.post("/auth/forgot", status_code=202, dependencies=[Depends(local_enabled)])
def request_email(data: EmailRequest, request: Request, response: Response, db=Depends(database)):
    if os.getenv("APP_ENV") != "prod":
        raise HTTPException(403, "Production mail only")
    response.headers["Cache-Control"] = "no-store"
    purpose = "reset_password" if request.url.path.endswith("/forgot") else "verify_email"
    email = str(data.email).lower()
    token = service.issue_email_token(db, email, purpose)
    if token:
        try:
            send_token(email, token, purpose)
        except MailUnavailable:
            db.rollback()
            # Identical response even on delivery failure; operator monitors SMTP logs.
            return {"accepted": True}
        db.commit()
    return {"accepted": True}

@router.post("/auth/reset", dependencies=[Depends(local_enabled)])
def reset_password(data: ResetPassword, response: Response, db=Depends(database)):
    if os.getenv("APP_ENV") != "prod":
        raise HTTPException(403, "Production mail only")
    if not service.reset_password(db, data.token, data.password):
        raise HTTPException(400, "Invalid or expired token")
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=True, samesite="strict")
    return {"reset": True}

"""Disposable PostgreSQL integration checks for self-service erasure."""
import os
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from fastapi import Response, HTTPException
from starlette.requests import Request
from sqlalchemy import select
from sqlalchemy.orm import Session as DB
from app.db import make_engine
from app.modules.identity import api, service, erasure
from app.modules.identity.models import Account, OneTimeToken, ExternalIdentity, PasswordCredential, Session
from app.modules.identity.security import token_hash
from app.modules.users.models import Profile, Settings

os.environ["APP_ENV"]="local"
engine=make_engine()
def req(token):
    return Request({"type":"http","method":"POST","path":"/","headers":[(b"cookie",f"{api.COOKIE}={token}".encode())]})
def denied(code, call):
    try:
        call()
    except HTTPException as e:
        assert e.status_code==code, e.status_code
    else:
        raise AssertionError("Unexpected success")

with DB(engine) as db:
    def create(email):
        token=service.register(db,email,"password-123","Tester",7)
        db.flush()
        assert service.verify_email(db,token)
        db.commit()
        first=service.login(db,email,"password-123")
        second=service.login(db,email,"password-123")
        db.commit()
        return db.scalar(select(Account).where(Account.email==email)).id,first,second
    uid,first,second=create("erasure@example.com")
    other,other_session,_=create("erasure-other@example.com")
    db.add(ExternalIdentity(provider="vk",subject="555000111",account_id=uid))
    db.commit()
    denied(401,lambda:erasure.request_deletion(req("invalid"),Response(),db))
    token=erasure.request_deletion(req(first),Response(),db)["test_deletion_token"]
    denied(429,lambda:erasure.request_deletion(req(first),Response(),db))
    db.rollback()
    denied(400,lambda:erasure.confirm_deletion(api.Verification(token=token),req(other_session),Response(),db))
    db.rollback()
    entry=db.get(OneTimeToken,token_hash(token))
    entry.expires_at=datetime.now(UTC)-timedelta(seconds=1)
    db.commit()
    denied(400,lambda:erasure.confirm_deletion(api.Verification(token=token),req(first),Response(),db))
    db.rollback()
    token=erasure.request_deletion(req(first),Response(),db)["test_deletion_token"]
    response=Response()
    assert erasure.confirm_deletion(api.Verification(token=token),req(first),response,db)=={"deleted":True}
    db.expire_all()
    assert db.get(Account,uid) is None
    assert db.get(Profile,uid) is None and db.get(Settings,uid) is None
    assert db.get(PasswordCredential,uid) is None
    assert db.get(ExternalIdentity,("vk","555000111")) is None
    assert db.get(OneTimeToken,token_hash(token)) is None
    assert service.current_account(db,first) is None and service.current_account(db,second) is None
    assert service.current_account(db,other_session).id==other
    denied(401,lambda:erasure.confirm_deletion(api.Verification(token=token),req(first),Response(),db))
    assert service.register(db,"erasure@example.com","password-123","New",7)
    db.rollback()
print("Account erasure: ownership, expiry, cooldown, replay, session revocation and email reuse")
engine.dispose()

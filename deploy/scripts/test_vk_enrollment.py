"""Disposable PostgreSQL integration test; no actual VK or SMTP requests."""
import os
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from fastapi import Response, HTTPException
from starlette.requests import Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.identity import vk, service
from app.modules.identity.models import Account, OAuthAttempt, ExternalIdentity, OAuthEnrollment
from app.modules.identity.security import new_token, token_hash

os.environ.update(APP_ENV="prod", VK_CLIENT_ID="12345", AUTH_PROD_ORIGIN="https://prod.example.com")
import tempfile
from pathlib import Path
ledger_dir=tempfile.TemporaryDirectory()
ledger=Path(ledger_dir.name)/'erased.jsonl'
ledger.touch()
os.environ['ERASURE_LEDGER']=str(ledger)
engine = make_engine()

def req(cookie="", query=""):
    return Request({"type":"http","method":"GET","path":"/","headers":[(b"cookie",cookie.encode())],"query_string":query.encode()})

def cookie(response, name):
    return next(v.split(";",1)[0].split("=",1)[1] for v in response.headers.getlist("set-cookie") if v.startswith(name+"=") and v.split(";",1)[0] != name+'=""')

with Session(engine) as db, patch.object(vk,"exchange",return_value=("987654321",None)), patch.object(vk,"send_token") as mail:
    state, browser = new_token(), new_token()
    db.add(OAuthAttempt(state_hash=token_hash(state), browser_hash=token_hash(browser), verifier=new_token(), expires_at=datetime.now(UTC)+timedelta(minutes=5)))
    db.commit()
    callback = req(f"{vk.FLOW}={browser}",f"state={state}&code=abc&device_id=xyz")
    result = vk.callback(callback,db)
    assert result.headers["location"] == "/#vk=email"
    enrollment = cookie(result,vk.ENROLL)
    assert vk.callback(callback,db).headers["location"] == "/#vk=invalid"
    request = req(f"{vk.ENROLL}={enrollment}")
    data = vk.Enrollment(email="vk-enrollment@example.com")
    assert vk.enrollment_status(request,Response(),db)=={"pending":True}
    try:
        vk.enroll(data,req(),Response(),db)
        raise AssertionError("Missing cookie accepted")
    except HTTPException as e:
        assert e.status_code==400
    assert vk.enroll(data,request,Response(),db)=={"accepted":True}
    assert vk.enrollment_status(request,Response(),db)=={"pending":False}
    account = db.scalar(select(Account).where(Account.email==str(data.email)))
    assert account.status=="pending" and account.email_verified_at is None
    assert db.get(ExternalIdentity,("vk","987654321")).account_id==account.id
    assert service.verify_email(db,mail.call_args.args[1])
    db.commit()
    try:
        vk.enroll(data,request,Response(),db)
        raise AssertionError("Replayed enrollment")
    except HTTPException as e:
        assert e.status_code==400
    other = new_token()
    db.add(OAuthEnrollment(token_hash=token_hash(other),provider="vk",subject="987654322",expires_at=datetime.now(UTC)+timedelta(minutes=15)))
    db.commit()
    try:
        vk.enroll(data,req(f"{vk.ENROLL}={other}"),Response(),db)
        raise AssertionError("Existing email linked automatically")
    except HTTPException as e:
        assert e.status_code==409
    assert db.get(ExternalIdentity,("vk","987654322")) is None
    state2,browser2=new_token(),new_token()
    db.add(OAuthAttempt(state_hash=token_hash(state2),browser_hash=token_hash(browser2),verifier=new_token(),expires_at=datetime.now(UTC)+timedelta(minutes=5)))
    db.commit()
    login=vk.callback(req(f"{vk.FLOW}={browser2}",f"state={state2}&code=abc&device_id=xyz"),db)
    assert login.headers["location"]=="/#vk=success"
    assert service.current_account(db,cookie(login,vk.COOKIE)).id==account.id
print("VK missing-email enrollment, confirmation, replay, collision and subsequent login passed")
engine.dispose()

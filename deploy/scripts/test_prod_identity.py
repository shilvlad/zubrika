"""Exercise production mail and recovery against disposable PostgreSQL, with mocked SMTP."""
import os
from unittest.mock import patch
from fastapi import Response, HTTPException
from starlette.requests import Request
from sqlalchemy.orm import Session
from app.db import make_engine
from app.modules.identity import api, service
from app.modules.identity.models import OneTimeToken
from datetime import UTC, datetime, timedelta

os.environ.update(APP_ENV="prod", AUTH_PROD_ORIGIN="https://prod.example.com", AUTH_DEV_TEST="false")
import tempfile
from pathlib import Path
ledger_dir=tempfile.TemporaryDirectory()
ledger=Path(ledger_dir.name)/'erased.jsonl'
ledger.touch()
os.environ['ERASURE_LEDGER']=str(ledger)
engine=make_engine()
def request(path):
    return Request({"type":"http","method":"POST","path":path,"headers":[]})
email="prod-identity@example.com"
password="first-password-123"
with Session(engine) as db, patch.object(api,"send_token") as mail:
    data=api.Registration(email=email,password=password)
    assert api.register(data,Response(),db)=={"accepted":True}
    token=mail.call_args.args[1]
    assert mail.call_args.args[2]=="verify_email"
    assert api.register(data,Response(),db)=={"accepted":True}
    assert mail.call_count==1
    from app.modules.identity.mail import MailUnavailable
    with patch.object(api,"send_token",side_effect=MailUnavailable("offline")):
        failed=api.Registration(email="prod-mail-failure@example.com",password=password,display_name="Test",current_grade=7)
        assert api.register(failed,Response(),db)=={"accepted":True}
        assert api.register(data,Response(),db)=={"accepted":True}
    from sqlalchemy import select
    from app.modules.identity.models import Account
    assert db.scalar(select(Account).where(Account.email=="prod-mail-failure@example.com")) is None
    assert service.login(db,email,password) is None
    assert api.verify(api.Verification(token=token),db)=={"verified":True}
    assert not service.verify_email(db,token)
    response=Response()
    assert api.login(api.Login(email=email,password=password),response,db)=={"authenticated":True}
    assert "Secure" in response.headers["set-cookie"] and "HttpOnly" in response.headers["set-cookie"]
    session_token=response.headers["set-cookie"].split(";",1)[0].split("=",1)[1]
    assert service.current_account(db,session_token)
    assert api.request_email(api.EmailRequest(email=email),request("/api/v1/auth/forgot"),Response(),db)=={"accepted":True}
    reset=mail.call_args.args[1]
    assert mail.call_args.args[2]=="reset_password"
    assert api.request_email(api.EmailRequest(email=email),request("/api/v1/auth/forgot"),Response(),db)=={"accepted":True}
    assert mail.call_count==2
    assert api.reset_password(api.ResetPassword(token=reset,password="second-password-123"),Response(),db)=={"reset":True}
    assert service.current_account(db,session_token) is None
    assert service.login(db,email,password) is None
    assert service.login(db,email,"second-password-123")
    assert not service.reset_password(db,reset,"third-password-123")
    db.rollback()
    # Persist each failed attempt, as the HTTP login handler does.
    for _ in range(service.LOGIN_FAILURE_LIMIT):
        try:
            api.login(api.Login(email=email,password="incorrect-password"),Response(),db)
        except HTTPException as exc:
            assert exc.status_code == 401
        else:
            raise AssertionError("Invalid credentials accepted")
    account=db.scalar(select(Account).where(Account.email==email))
    assert account.failed_logins == service.LOGIN_FAILURE_LIMIT
    start=account.login_window_at
    assert service.login(db,email,"second-password-123") is None
    assert account.login_window_at == start
    account.login_window_at=datetime.now(UTC)-service.LOGIN_WINDOW-timedelta(seconds=1)
    db.commit()
    assert service.login(db,email,"second-password-123")
    assert account.failed_logins == 0 and account.login_window_at is None
    db.commit()
print("Production identity: no exposed token, verify, TLS cookie, reset, cooldown, revoked session")
engine.dispose()

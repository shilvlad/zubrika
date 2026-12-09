"""Disposable PostgreSQL retention and deletion-ledger recovery test."""
import os
import tempfile
from pathlib import Path
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session as DB
from app.db import make_engine
from app.modules.identity import service, retention, erasure, erasure_ledger
from app.modules.identity.models import Account, Session, OneTimeToken, OAuthAttempt, OAuthEnrollment
from app.modules.identity.security import new_token, token_hash
from app.modules.users.models import Profile

os.environ["APP_ENV"]="prod"
engine=make_engine()
now=datetime.now(UTC)
with tempfile.TemporaryDirectory() as root:
    ledger=Path(root)/"erased.jsonl"
    ledger.touch()
    os.environ["ERASURE_LEDGER"]=str(ledger)
    with DB(engine) as db:
        def register(email, age=0, verify=False):
            token=service.register(db,email,"password-123","Ученик",7)
            db.flush()
            account=db.scalar(select(Account).where(Account.email==email))
            account.created_at=now-timedelta(days=age)
            if verify:
                assert service.verify_email(db,token)
            db.commit()
            return account.id
        old=register("retention-old@example.com",8)
        fresh=register("retention-fresh@example.com")
        active=register("retention-active@example.com",8,True)
        restored=register("retention-restored@example.com",1,True)
        live=service.login(db,"retention-active@example.com","password-123")
        stale=service.login(db,"retention-active@example.com","password-123")
        db.flush()
        db.get(Session,token_hash(stale)).expires_at=now-timedelta(seconds=1)
        raw=new_token()
        db.add(OAuthEnrollment(token_hash=token_hash(raw),provider="vk",subject="888123456",expires_at=now-timedelta(seconds=1)))
        state=new_token()
        db.add(OAuthAttempt(state_hash=token_hash(state),browser_hash=token_hash(new_token()),verifier=new_token(),expires_at=now-timedelta(seconds=1)))
        db.commit()
        # Simulate the account rows present after restoring a pre-deletion dump.
        erasure_ledger.record(restored)
        assert not service.login(db,"retention-restored@example.com","password-123")
        db.rollback()
        result=retention.cleanup(db,now)
        db.commit()
        db.expire_all()
        assert result["replayed_erasures"]>=1 and result["pending_accounts"]>=1
        assert db.get(Account,old) is None and db.get(Profile,old) is None
        assert db.get(Account,restored) is None and db.get(Profile,restored) is None
        assert db.get(Account,fresh) is not None
        assert db.get(Account,active) is not None
        assert service.current_account(db,live).id==active
        assert db.get(Session,token_hash(stale)) is None
        assert db.get(OAuthEnrollment,token_hash(raw)) is None
        assert db.get(OAuthAttempt,token_hash(state)) is None
        assert not db.scalar(select(OneTimeToken).where(OneTimeToken.account_id==active,OneTimeToken.used_at.is_not(None)))
        assert {old,restored} <= erasure_ledger.read_ids()
        assert erasure.replay_erasures(db)==0
        db.rollback()
        ledger.unlink()
        try:
            service.current_account(db,live)
        except erasure_ledger.LedgerUnavailable:
            pass
        else:
            raise AssertionError("Missing ledger accepted")
        ledger.write_text("invalid json\n")
        try:
            erasure_ledger.read_ids()
        except erasure_ledger.LedgerUnavailable:
            pass
        else:
            raise AssertionError("Corrupt ledger accepted")
engine.dispose()
print("Retention, deletion replay, session isolation and missing/corrupt ledger checks passed")

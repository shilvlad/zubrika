"""Durable deletion intents stored independently of PostgreSQL dumps.

Only UUIDs and UTC timestamps are retained. The operator must protect and
preserve this ledger independently of the database. Missing/corrupt ledger
fails closed in production. Never reconstruct it from a database backup.
"""
import fcntl
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID
from app.modules.identity import erasure_remote

class LedgerUnavailable(RuntimeError):
    pass

def path():
    value = os.getenv("ERASURE_LEDGER", "")
    if not value and os.getenv("APP_ENV") == "prod":
        raise LedgerUnavailable("Erasure ledger is not configured")
    return Path(value) if value else None

def read_rows(stream):
    rows = {}
    for line in stream:
        uid, row = erasure_remote.decode(line)
        rows[uid] = row
    return rows

def read_ids():
    ledger = path()
    if ledger is None:
        return set()
    try:
        with ledger.open("r", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            return set(read_rows(stream))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise LedgerUnavailable("Erasure ledger unavailable or invalid") from None

def record(uid):
    ledger = path()
    if ledger is None:
        return
    try:
        # r+ deliberately refuses to create a missing ledger.
        with ledger.open("r+", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            rows = read_rows(stream)
            uid = UUID(str(uid))
            row = rows.get(uid) or {"account_id":str(uid),"recorded_at":datetime.now(UTC).isoformat()}
            erasure_remote.record(row)
            if uid not in rows:
                stream.seek(0, os.SEEK_END)
                stream.write(json.dumps(row, separators=(",",":"))+"\n")
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, ValueError, TypeError, KeyError, erasure_remote.RemoteUnavailable):
        raise LedgerUnavailable("Erasure ledger write failed") from None

def denied(uid):
    return uid in read_ids()


def reconcile():
    if not erasure_remote.enabled():
        return
    ledger = path()
    if ledger is None:
        raise LedgerUnavailable("Local erasure ledger is not configured")
    try:
        with ledger.open("r+", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            local = read_rows(stream)
            merged = erasure_remote.reconcile(local)
            stream.seek(0, os.SEEK_END)
            for uid, row in merged.items():
                if uid not in local:
                    stream.write(json.dumps(row, separators=(",", ":"))+"\n")
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, ValueError, TypeError, KeyError, erasure_remote.RemoteUnavailable):
        raise LedgerUnavailable("Independent erasure ledger reconciliation failed") from None

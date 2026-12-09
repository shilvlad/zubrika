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

class LedgerUnavailable(RuntimeError):
    pass

def path():
    value = os.getenv("ERASURE_LEDGER", "")
    if not value and os.getenv("APP_ENV") == "prod":
        raise LedgerUnavailable("Erasure ledger is not configured")
    return Path(value) if value else None

def read_ids():
    ledger = path()
    if ledger is None:
        return set()
    try:
        with ledger.open("r", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            ids = set()
            for line in stream:
                row = json.loads(line)
                if set(row) != {"account_id","recorded_at"}:
                    raise ValueError("Invalid record")
                timestamp = datetime.fromisoformat(row["recorded_at"])
                if timestamp.utcoffset() is None:
                    raise ValueError("Invalid timestamp")
                ids.add(UUID(row["account_id"]))
            return ids
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise LedgerUnavailable("Erasure ledger unavailable or invalid") from None

def record(uid):
    ledger = path()
    if ledger is None:
        return
    # Validate existing ledger before accepting another deletion intent.
    read_ids()
    try:
        # r+ deliberately refuses to create a missing ledger.
        with ledger.open("r+", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.seek(0, os.SEEK_END)
            stream.write(json.dumps({"account_id":str(UUID(str(uid))),"recorded_at":datetime.now(UTC).isoformat()}, separators=(",",":"))+"\n")
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, ValueError):
        raise LedgerUnavailable("Erasure ledger write failed") from None

def denied(uid):
    return uid in read_ids()

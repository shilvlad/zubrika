"""Independent SFTP deletion intents; immutable UUID filenames."""
import json
import os
import posixpath
import stat
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

class RemoteUnavailable(RuntimeError):
    pass

def enabled():
    return os.getenv("ERASURE_REMOTE_REQUIRED") == "true"

def decode(raw):
    row = json.loads(raw)
    if not isinstance(row, dict) or set(row) != {"account_id", "recorded_at"}:
        raise ValueError("Invalid deletion record")
    if not isinstance(row["account_id"], str) or not isinstance(row["recorded_at"], str):
        raise ValueError("Invalid deletion record types")
    uid = UUID(row["account_id"])
    if datetime.fromisoformat(row["recorded_at"]).utcoffset() is None:
        raise ValueError("Invalid timestamp")
    return uid, row

@contextmanager
def connection():
    import paramiko
    client = paramiko.SSHClient()
    try:
        client.load_host_keys(os.environ["ERASURE_REMOTE_KNOWN_HOSTS"])
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(os.environ["ERASURE_REMOTE_HOST"],
                       port=int(os.getenv("ERASURE_REMOTE_PORT", "22")),
                       username=os.environ["ERASURE_REMOTE_USER"],
                       password=Path(os.environ["ERASURE_REMOTE_PASSWORD_FILE"]).read_text().rstrip("\r\n"),
                       look_for_keys=False, allow_agent=False,
                       timeout=5, banner_timeout=5, auth_timeout=5, channel_timeout=5)
        with client.open_sftp() as sftp:
            sftp.get_channel().settimeout(5)
            yield sftp
    except Exception:
        raise RemoteUnavailable("Independent erasure ledger unavailable") from None
    finally:
        client.close()

def directory():
    return os.environ["ERASURE_REMOTE_DIR"]

def read_record(sftp, name):
    with sftp.open(name, "rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("Oversized record")
    return decode(raw)

def put(sftp, row):
    uid = UUID(row["account_id"])
    target = posixpath.join(directory(), str(uid)+".json")
    temporary = posixpath.join(directory(), "."+str(uuid4())+".tmp")
    try:
        try:
            existing, _ = read_record(sftp, target)
        except FileNotFoundError:
            pass
        else:
            if existing != uid:
                raise ValueError("Record mismatch")
            return
        with sftp.open(temporary, "wx") as stream:
            stream.write(json.dumps(row, separators=(",", ":")).encode()+b"\n")
            stream.flush()
        # Standard SFTP rename must not replace an existing destination.
        try:
            sftp.rename(temporary, target)
        except OSError:
            existing, _ = read_record(sftp, target)
            if existing != uid:
                raise ValueError("Record mismatch")
        existing, _ = read_record(sftp, target)
        if existing != uid:
            raise ValueError("Record mismatch")
    finally:
        try:
            sftp.remove(temporary)
        except OSError:
            pass

def record(row):
    if enabled():
        with connection() as sftp:
            put(sftp, row)

def reconcile(local):
    """Union of local and remote intents; never replace the remote journal."""
    if not enabled():
        return local
    with connection() as sftp:
        remote = {}
        for entry in sftp.listdir_attr(directory()):
            name = entry.filename
            if name.startswith(".") and name.endswith(".tmp"):
                continue
            if not name.endswith(".json") or not stat.S_ISREG(entry.st_mode):
                raise ValueError("Unexpected ledger entry")
            uid, row = read_record(sftp, posixpath.join(directory(), name))
            if name != str(uid)+".json":
                raise ValueError("Record filename mismatch")
            remote[uid] = row
        for uid, row in local.items():
            if uid not in remote:
                put(sftp, row)
        return {**local, **remote}

import hashlib
import secrets
from threading import BoundedSemaphore
from contextlib import contextmanager

# A single Uvicorn worker: at most 4 concurrent 64 MiB hashes.
_slots = BoundedSemaphore(4)

class PasswordBusy(RuntimeError):
    pass

@contextmanager
def password_slot():
    if not _slots.acquire(blocking=False):
        raise PasswordBusy('Password processing busy')
    try:
        yield
    finally:
        _slots.release()

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

# Argon2id: 64 MiB, three passes, two lanes.
hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    with password_slot():
        return hasher.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        with password_slot():
            return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)

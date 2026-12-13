"""The PIN for reveals (ADR 0015): stdlib scrypt, a stored lockout, audit rows for failures.

The PIN is never stored, only its scrypt hash and salt. The lock state lives in the database
because the CLI process ends after each command. All functions run inside one writer job.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlcipher3

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.memory.audit import write_audit
from pixelpal.times import utc_text

SCRYPT_KEY_BYTES = 32
SALT_BYTES = 16
DEFAULT_ROUTE = "cli:pin"


class PinNotSetError(Exception):
    """No PIN is set yet. Run `pp pin set`."""


class PinTooShortError(ValueError):
    """The new PIN has fewer digits than the config minimum."""


class PinMismatchError(ValueError):
    """The two entries of the new PIN differ."""


@dataclass(frozen=True)
class PinParams:
    """Start values from config (ADR 0015). `from_settings` builds them."""

    min_length: int
    max_tries: int
    lock_seconds: int
    lock_growth: float
    scrypt_n: int
    scrypt_r: int
    scrypt_p: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "PinParams":
        return cls(
            min_length=settings.pin_min_length,
            max_tries=settings.pin_max_tries,
            lock_seconds=settings.pin_lock_minutes * 60,
            lock_growth=settings.pin_lock_growth,
            scrypt_n=settings.pin_scrypt_n,
            scrypt_r=settings.pin_scrypt_r,
            scrypt_p=settings.pin_scrypt_p,
        )


@dataclass(frozen=True)
class PinResult:
    ok: bool
    locked_until: datetime | None
    remaining: int  # wrong tries left before the next lock


def _scrypt(pin: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=SCRYPT_KEY_BYTES)


def pin_is_set(conn: sqlcipher3.Connection) -> bool:
    return conn.execute(load_sql("internal/select_pin_state.sql")).fetchone() is not None


def check_new_pin(pin: str, again: str, params: PinParams) -> None:
    """Refuse a new PIN that is too short or typed differently the second time."""
    if len(pin) < params.min_length:
        raise PinTooShortError(f"the PIN needs at least {params.min_length} characters")
    if not hmac.compare_digest(pin.encode(), again.encode()):
        raise PinMismatchError("the two entries are not the same")


def set_pin(
    conn: sqlcipher3.Connection,
    pin: str,
    now: datetime,
    *,
    params: PinParams,
    hmac_key: bytes,
    route: str = DEFAULT_ROUTE,
) -> None:
    if len(pin) < params.min_length:
        raise PinTooShortError(f"the PIN needs at least {params.min_length} characters")
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(pin, salt, params.scrypt_n, params.scrypt_r, params.scrypt_p)
    conn.execute(
        load_sql("internal/upsert_pin_state.sql"),
        (digest, salt, params.scrypt_n, params.scrypt_r, params.scrypt_p, utc_text(now)),
    )
    write_audit(conn, "pin_set", now, route=route, hmac_key=hmac_key, status="ok")


def _save_state(
    conn: sqlcipher3.Connection,
    failed: int,
    locked_until: datetime | None,
    level: int,
    now: datetime,
) -> None:
    until = None if locked_until is None else utc_text(locked_until)
    conn.execute(load_sql("internal/update_pin_state.sql"), (failed, until, level, utc_text(now)))


def _audit_failure(
    conn: sqlcipher3.Connection, now: datetime, route: str, hmac_key: bytes, status: str
) -> None:
    write_audit(conn, "pin_failed", now, route=route, hmac_key=hmac_key, status=status)


def verify_pin(
    conn: sqlcipher3.Connection,
    pin: str,
    now: datetime,
    *,
    params: PinParams,
    hmac_key: bytes,
    route: str = DEFAULT_ROUTE,
) -> PinResult:
    """Check a PIN. A locked PIN refuses every try, even the right one, until the lock ends."""
    row = conn.execute(load_sql("internal/select_pin_state.sql")).fetchone()
    if row is None:
        raise PinNotSetError("no PIN is set")
    stored, salt, n, r, p, failed, locked_text, level = row
    locked_until = None if locked_text is None else datetime.fromisoformat(locked_text)
    if locked_until is not None and now < locked_until:
        _audit_failure(conn, now, route, hmac_key, "locked")
        return PinResult(False, locked_until, 0)
    digest = _scrypt(pin, salt, n, r, p)
    if hmac.compare_digest(digest, stored):
        _save_state(conn, 0, None, 0, now)
        return PinResult(True, None, params.max_tries)
    _audit_failure(conn, now, route, hmac_key, "wrong")
    failed += 1
    if failed < params.max_tries:
        _save_state(conn, failed, None, level, now)
        return PinResult(False, None, params.max_tries - failed)
    # Each new lock lasts `lock_growth` times longer than the one before.
    lock = timedelta(seconds=params.lock_seconds * params.lock_growth**level)
    _save_state(conn, 0, now + lock, level + 1, now)
    return PinResult(False, now + lock, 0)

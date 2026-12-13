from datetime import UTC, datetime, timedelta

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.security.pin import (
    PinNotSetError,
    PinParams,
    PinTooShortError,
    set_pin,
    verify_pin,
)

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
KEY = bytes.fromhex("ab" * 32)
# Small scrypt cost keeps the unit tests fast; the real cost is a config value.
PARAMS = PinParams(
    min_length=6,
    max_tries=5,
    lock_seconds=900,
    lock_growth=2.0,
    scrypt_n=2**4,
    scrypt_r=8,
    scrypt_p=1,
)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def test_pin_verifies_when_correct(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    result = verify_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    assert result.ok
    assert result.locked_until is None


def wrong_tries(conn: sqlcipher3.Connection, count: int, now: datetime = NOW) -> None:
    for _ in range(count):
        verify_pin(conn, "000000", now, params=PARAMS, hmac_key=KEY)


def test_lock_after_five_wrong_tries(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    wrong_tries(conn, 5)
    # Even the right PIN is refused while the lock holds.
    result = verify_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    assert not result.ok
    assert result.locked_until == NOW + timedelta(minutes=15)
    assert result.remaining == 0


def test_failed_try_written_to_audit_log(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    verify_pin(conn, "111111", NOW, params=PARAMS, hmac_key=KEY, route="cli:doc-reveal")

    rows = conn.execute(
        "select at_utc, event, route, request_hmac, result_count, status from audit_log"
        " where event = 'pin_failed'"
    ).fetchall()
    assert len(rows) == 1
    at_utc, event, route, request_hmac, result_count, status = rows[0]
    assert (at_utc, event, route) == ("2026-12-13T12:00:00Z", "pin_failed", "cli:doc-reveal")
    assert (result_count, status) == (0, "wrong")
    assert len(request_hmac) == 64
    assert "111111" not in repr(rows)


def test_audit_log_refuses_update_and_delete(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    with pytest.raises(sqlcipher3.Error, match="append-only"):
        conn.execute("update audit_log set status = 'x'")
    with pytest.raises(sqlcipher3.Error, match="append-only"):
        conn.execute("delete from audit_log")


def test_lock_ends_when_time_passes(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)
    wrong_tries(conn, 5)

    later = NOW + timedelta(minutes=15, seconds=1)
    result = verify_pin(conn, "483920", later, params=PARAMS, hmac_key=KEY)

    assert result.ok


def test_second_lock_lasts_longer_when_wrong_tries_repeat(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)
    wrong_tries(conn, 5)
    later = NOW + timedelta(minutes=16)

    wrong_tries(conn, 4, later)
    result = verify_pin(conn, "000000", later, params=PARAMS, hmac_key=KEY)

    assert result.locked_until == later + timedelta(minutes=30)


def test_correct_pin_resets_the_counter(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)
    wrong_tries(conn, 4)

    assert verify_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY).ok
    result = verify_pin(conn, "000000", NOW, params=PARAMS, hmac_key=KEY)

    assert (result.ok, result.remaining) == (False, 4)


def test_locked_try_is_written_to_audit_log(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)
    wrong_tries(conn, 5)

    verify_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    statuses = [
        r[0] for r in conn.execute("select status from audit_log where event = 'pin_failed'")
    ]
    assert statuses == ["wrong"] * 5 + ["locked"]


def test_short_pin_refused_when_below_minimum(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(PinTooShortError):
        set_pin(conn, "12345", NOW, params=PARAMS, hmac_key=KEY)


def test_verify_refused_when_no_pin_set(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(PinNotSetError):
        verify_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)


def test_pin_not_in_state_row_when_set(conn: sqlcipher3.Connection) -> None:
    set_pin(conn, "483920", NOW, params=PARAMS, hmac_key=KEY)

    dump = repr(conn.execute("select * from pin_state").fetchall())

    assert "483920" not in dump

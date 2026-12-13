# ruff: noqa: F811 - the conn fixture is imported and used by name
import pytest
import sqlcipher3
from tests.unit.test_forget import HASH, KEY, NOW, OTHER, conn, seed_photo  # noqa: F401
from tests.unit.test_forget_person import seed_people

from pixelpal.memory.forget import forget_person_conn, forget_photo_conn


def audit_rows(conn: sqlcipher3.Connection) -> list[tuple[object, ...]]:
    sql = "select event, route, status, request_hmac from audit_log"
    return [tuple(r) for r in conn.execute(sql).fetchall()]


def test_forget_photo_writes_audit_row_without_identifier(conn: sqlcipher3.Connection) -> None:
    seed_photo(conn, HASH)

    forget_photo_conn(conn, HASH, now=NOW, hmac_key=KEY)

    rows = audit_rows(conn)
    assert [r[:3] for r in rows] == [("forget", "forget:photo", "ok")]
    assert HASH not in str(rows[0][3])
    assert len(str(rows[0][3])) == 64  # a keyed HMAC, not the id


def test_forget_person_writes_audit_row(conn: sqlcipher3.Connection) -> None:
    seed_people(conn)

    forget_person_conn(conn, 1, now=NOW, hmac_key=KEY)

    assert [r[:3] for r in audit_rows(conn)] == [("forget", "forget:person", "ok")]


def test_audit_log_stays_append_only_after_forget(conn: sqlcipher3.Connection) -> None:
    seed_photo(conn, HASH)
    forget_photo_conn(conn, HASH, now=NOW, hmac_key=KEY)

    with pytest.raises(sqlcipher3.IntegrityError):
        conn.execute("delete from audit_log")

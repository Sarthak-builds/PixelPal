import pytest
import sqlcipher3
from tests.unit.test_facts import NOW
from tests.unit.test_tombstones import KEY, fresh

from pixelpal.memory.audit import write_audit


def test_audit_row_holds_no_request_text_when_written() -> None:
    conn = fresh()

    write_audit(
        conn, "forget", NOW, route="forget:file", hmac_key=KEY, request="secret.txt", status="ok"
    )

    [row] = conn.execute("select * from audit_log").fetchall()
    assert "forget:file" in row
    assert "secret.txt" not in str(row)


def test_audit_log_refuses_delete_when_row_exists() -> None:
    conn = fresh()
    write_audit(conn, "forget", NOW, route="forget:file", hmac_key=KEY, status="ok")

    with pytest.raises(sqlcipher3.Error):
        conn.execute("delete from audit_log")

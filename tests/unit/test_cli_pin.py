from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

PIN = "483920"
NEW_PIN = "715204"


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PP_PIN_SCRYPT_N", "16")


class Cli:
    def __init__(self, tmp_path: Path, key_store: FakeKeyStore) -> None:
        self.path = tmp_path / "PixelPal" / "pixelpal.db"
        self.key_store = key_store
        self.hmac_store = FakeKeyStore()
        self.runner = CliRunner()
        self.app: typer.Typer = make_app(
            lambda: key_store, hmac_store_factory=lambda: self.hmac_store
        )
        assert self.runner.invoke(self.app, ["init"]).exit_code == 0

    def invoke(self, *args: str, input: str | None = None) -> tuple[int, str]:
        result = self.runner.invoke(self.app, list(args), input=input)
        return result.exit_code, result.output

    def connect(self) -> sqlcipher3.Connection:
        assert self.key_store.key is not None
        return open_encrypted(self.path, self.key_store.key)

    def pin_set(self, *lines: str) -> tuple[int, str]:
        return self.invoke("pin", "set", input="".join(f"{line}\n" for line in lines))


@pytest.fixture
def cli(tmp_path: Path, key_store: FakeKeyStore) -> Cli:
    return Cli(tmp_path, key_store)


def test_pin_set_stores_hash_and_prints_no_pin_when_first_time(cli: Cli) -> None:
    code, output = cli.pin_set(PIN, PIN)

    assert code == 0
    assert PIN not in output
    conn = cli.connect()
    assert conn.execute("select count(*) from pin_state").fetchone()[0] == 1
    assert conn.execute("select event from audit_log").fetchall() == [("pin_set",)]
    conn.close()
    assert cli.hmac_store.key is not None  # the audit tag used the HMAC key store, not the db key


def test_pin_set_refused_when_pin_too_short(cli: Cli) -> None:
    code, output = cli.pin_set("123", "123")

    assert code == 1
    assert "at least 6" in output
    conn = cli.connect()
    assert conn.execute("select count(*) from pin_state").fetchone()[0] == 0


def test_pin_set_refused_when_two_entries_differ(cli: Cli) -> None:
    code, output = cli.pin_set(PIN, NEW_PIN)

    assert code == 1
    assert "not the same" in output
    assert PIN not in output
    assert NEW_PIN not in output


def test_pin_set_asks_old_pin_when_pin_exists(cli: Cli) -> None:
    cli.pin_set(PIN, PIN)

    code, _ = cli.pin_set("000000", NEW_PIN, NEW_PIN)

    assert code == 1
    conn = cli.connect()
    statuses = conn.execute("select event, status from audit_log order by id").fetchall()
    assert statuses == [("pin_set", "ok"), ("pin_failed", "wrong")]
    conn.close()
    assert cli.pin_set(PIN, NEW_PIN, NEW_PIN)[0] == 0


def test_pin_never_in_db_file_bytes_when_set(cli: Cli) -> None:
    cli.pin_set(PIN, PIN)
    cli.pin_set("000000")  # a wrong old PIN must not be stored either

    for file in cli.path.parent.glob("pixelpal.db*"):
        data = file.read_bytes()
        assert PIN.encode() not in data
        assert b"000000" not in data

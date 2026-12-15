from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from tests.unit.facts_helpers import add_self
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

pytestmark = pytest.mark.usefixtures("fast_scrypt")
Setup = tuple[typer.Typer, Path, FakeKeyStore]


@pytest.fixture
def setup(tmp_path: Path, key_store: FakeKeyStore) -> Setup:
    app = make_app(lambda: key_store, hmac_store_factory=lambda: FakeKeyStore())
    assert CliRunner().invoke(app, ["init"]).exit_code == 0
    return app, tmp_path / "PixelPal" / "pixelpal.db", key_store


def seed(path: Path, key_store: FakeKeyStore, drop_facts: bool = False) -> None:
    conn: sqlcipher3.Connection = open_encrypted(path, str(key_store.key))
    try:
        add_self(conn)
        if drop_facts:
            conn.execute("drop table facts")
        conn.commit()
    finally:
        conn.close()


def test_facts_prints_zero_when_no_facts(setup: Setup) -> None:
    app, _, _ = setup

    result = CliRunner().invoke(app, ["facts"])

    assert result.exit_code == 0
    assert result.output.strip() == "Facts: 0 current."

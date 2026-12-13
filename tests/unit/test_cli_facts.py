from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from tests.unit.test_facts_documents import add_document, add_self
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
        add_document(conn, "aadhaar", masked="XXXX XXXX 4321")
        if drop_facts:
            conn.execute("drop table facts")
        conn.commit()
    finally:
        conn.close()


def test_facts_lists_ids_and_counts_without_values_when_facts_exist(setup: Setup) -> None:
    app, path, key_store = setup
    seed(path, key_store)
    assert CliRunner().invoke(app, ["consolidate"]).exit_code == 0

    result = CliRunner().invoke(app, ["facts"])

    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines[0] == "Facts: 1 current."
    assert "holds_aadhaar" in lines[1] and "person:1" in lines[1] and "document:1" in lines[1]
    assert "XXXX" not in result.output and "4321" not in result.output


def test_facts_prints_zero_when_no_facts(setup: Setup) -> None:
    app, _, _ = setup

    result = CliRunner().invoke(app, ["facts"])

    assert result.exit_code == 0
    assert result.output.strip() == "Facts: 0 current."


def test_consolidate_exits_one_and_names_step_when_a_step_fails(setup: Setup) -> None:
    app, path, key_store = setup
    seed(path, key_store, drop_facts=True)

    result = CliRunner().invoke(app, ["consolidate"])

    assert result.exit_code == 1
    assert "facts_documents" in result.output

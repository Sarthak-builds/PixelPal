from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

pytestmark = pytest.mark.usefixtures("fast_scrypt")

NOW = "2026-12-13T12:00:00Z"
HASH = "a" * 64


@pytest.fixture
def setup(tmp_path: Path, key_store: FakeKeyStore) -> tuple[typer.Typer, Path, FakeKeyStore]:
    app = make_app(lambda: key_store)
    assert CliRunner().invoke(app, ["init"]).exit_code == 0
    return app, tmp_path / "PixelPal" / "pixelpal.db", key_store


def seed_lineage(path: Path, key_store: FakeKeyStore) -> None:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        conn.execute(
            "insert into derivations (process, version, params, input_hash, recorded_at_utc)"
            " values ('episodes', '1', '{}', 'h', ?)",
            (NOW,),
        )
        conn.execute(
            "insert into lineage (output_kind, output_id, input_kind, input_id, derivation_id)"
            " values ('episode', '7', 'photo', ?, 1), ('episode', '7', 'photo', 'missing', 1)",
            (HASH,),
        )
        conn.commit()
    finally:
        conn.close()


def test_explain_prints_indented_tree_when_lineage_exists(
    setup: tuple[typer.Typer, Path, FakeKeyStore],
) -> None:
    app, path, key_store = setup
    seed_lineage(path, key_store)

    result = CliRunner().invoke(app, ["explain", "episode", "7"])

    lines = result.output.splitlines()
    assert result.exit_code == 0
    assert lines[0].startswith("episode 7  process=episodes  version=1")
    assert lines[1].startswith(f"  photo {HASH[:12]}")
    assert HASH not in result.output


def test_explain_exits_one_when_root_has_no_lineage(
    setup: tuple[typer.Typer, Path, FakeKeyStore],
) -> None:
    app, _, _ = setup

    result = CliRunner().invoke(app, ["explain", "fact", "9"])

    assert result.exit_code == 1
    assert "no lineage" in result.output

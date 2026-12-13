import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from tests.unit.test_fts import connect_memory
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.derivations import add_lineage, record_derivation
from pixelpal.memory.provenance import explain
from pixelpal.query.answers import store_answer
from pixelpal.query.types import PlanResult

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
PLAN = PlanResult(episode_ids=(7, 8), fact_ids=(1,), photo_ids=("h1", "h2"))


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def test_store_answer_returns_id_and_holds_ids(conn: sqlcipher3.Connection) -> None:
    first = store_answer(conn, NOW, "who_with", PLAN)
    second = store_answer(conn, NOW, "timeline", PLAN)

    row = conn.execute(
        "select intent, episode_ids, fact_ids, photo_ids from answers where id=?", (first,)
    ).fetchone()
    assert second == first + 1
    assert row[0] == "who_with"
    assert [json.loads(v) for v in row[1:]] == [[7, 8], [1], ["h1", "h2"]]


def test_explain_answer_lists_episode_fact_and_photo_nodes(conn: sqlcipher3.Connection) -> None:
    derivation = record_derivation(conn, "episodes", "1", {}, "x", now=NOW)
    assert derivation is not None
    add_lineage(conn, derivation, ("fact", "1"), [("episode", "7")])
    answer_id = store_answer(conn, NOW, "who_with", PLAN)

    tree = explain(conn, "answer", str(answer_id))

    kinds = [(c.kind, c.id) for c in tree.root.children]
    assert tree.root.kind == "answer"
    assert kinds == [
        ("episode", "7"),
        ("episode", "8"),
        ("fact", "1"),
        ("photo", "h1"),
        ("photo", "h2"),
    ]
    fact = tree.root.children[2]
    assert [(c.kind, c.id) for c in fact.children] == [("episode", "7")]


def test_explain_unknown_answer_is_a_gap(conn: sqlcipher3.Connection) -> None:
    assert explain(conn, "answer", "99").root.gap


@pytest.fixture
def setup(tmp_path: Path, key_store: FakeKeyStore) -> tuple[typer.Typer, Path, FakeKeyStore]:
    app = make_app(lambda: key_store)
    assert CliRunner().invoke(app, ["init"]).exit_code == 0
    return app, tmp_path / "PixelPal" / "pixelpal.db", key_store


@pytest.mark.usefixtures("fast_scrypt")
def test_cli_explain_answer_prints_the_tree(setup: tuple[typer.Typer, Path, FakeKeyStore]) -> None:
    app, path, key_store = setup
    assert key_store.key is not None
    db: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        answer_id = store_answer(db, NOW, "who_with", PLAN)
        db.commit()
    finally:
        db.close()

    result = CliRunner().invoke(app, ["explain", "answer", str(answer_id)])

    lines = result.output.splitlines()
    assert result.exit_code == 0
    assert lines[0].startswith(f"answer {answer_id}")
    assert "  episode 7" in lines
    assert "  photo h1" in lines


@pytest.mark.usefixtures("fast_scrypt")
def test_cli_explain_answer_exits_1_when_unknown(
    setup: tuple[typer.Typer, Path, FakeKeyStore],
) -> None:
    app, _, _ = setup

    result = CliRunner().invoke(app, ["explain", "answer", "99"])

    assert result.exit_code == 1
    assert "unknown answer" in result.output

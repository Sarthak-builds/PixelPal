import re
from pathlib import Path

import numpy as np
import pytest
import typer
from conftest import FakeKeyStore
from tests.unit.test_facts_episodes import add_episode
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.perception.embedder import FakeEmbedder

EMBEDDER = FakeEmbedder()
SECRET_TEXT = "invoice for the blue kayak"


def photo_lines(output: str) -> list[str]:
    """The lines that start with a 12-character photo id prefix (a hex string)."""
    return [ln for ln in output.splitlines() if re.match(r"^[0-9a-f]{12}(\s|$)", ln)]


def setup_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> tuple[CliRunner, typer.Typer]:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    runner = CliRunner()
    app = make_app(
        lambda: key_store,
        text_embedder_factory=lambda: EMBEDDER,
        hmac_store_factory=lambda: FakeKeyStore(),
    )
    runner.invoke(app, ["init"])
    assert key_store.key is not None
    conn = open_encrypted(tmp_path / "data" / "pixelpal.db", key_store.key)
    try:
        for name, year, text in (("a" * 64, 2023, SECRET_TEXT), ("b" * 64, 2024, "goa beach")):
            conn.execute(
                "insert into photos (content_hash, taken_at_utc, recorded_at)"
                " values (?, ?, '2026-01-01T00:00:00Z')",
                (name, f"{year}-06-01T10:00:00Z"),
            )
            vector = EMBEDDER.embed_text([text])[0].astype(np.float32).tobytes()
            conn.execute(
                "insert into vec_img_eg2_768 (content_hash, taken_year, embedding)"
                " values (?, ?, ?)",
                (name, year, vector),
            )
            conn.execute(
                "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
                " recorded_at) values (?, ?, 'en', 'fake', 'fake-1', '2026-01-01T00:00:00Z')",
                (name, text),
            )
        conn.commit()
    finally:
        conn.close()
    return runner, app


def test_ask_returns_photo_ids_and_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["ask", "kayak"])

    assert result.exit_code == 0
    first = photo_lines(result.output)[0]
    assert first.startswith("a" * 12)
    assert "fts#1" in first  # provenance: which retriever found it, at which rank
    assert "a" * 13 not in result.output  # a prefix, not the full hash
    assert SECRET_TEXT not in result.output  # OCR text is never printed
    assert str(tmp_path) not in result.output


def test_ask_keeps_only_the_year_when_year_option_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["ask", "kayak", "--year", "2024"])

    assert result.exit_code == 0
    assert "b" * 12 in result.output
    assert "a" * 12 not in result.output


def test_ask_prints_at_most_limit_results_when_limit_option_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["ask", "kayak", "--limit", "1"])

    assert result.exit_code == 0
    assert len(photo_lines(result.output)) == 1


def test_ask_refuses_when_database_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    app = make_app(lambda: key_store, text_embedder_factory=lambda: EMBEDDER)

    result = CliRunner().invoke(app, ["ask", "kayak"])

    assert result.exit_code == 1
    assert "pp init" in result.output


def test_ask_prints_answer_chips_and_source_id_when_question_has_an_intent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)
    assert key_store.key is not None
    conn = open_encrypted(tmp_path / "data" / "pixelpal.db", key_store.key)
    try:
        # A zero count now declines, so the count question needs one real episode.
        add_episode(conn, 1, 0)
        conn.commit()
    finally:
        conn.close()

    result = runner.invoke(app, ["ask", "how many times did I go out"])

    assert result.exit_code == 0
    assert "events" in result.output
    assert "Sources: pp explain answer 1" in result.output
    assert str(tmp_path) not in result.output


def test_ask_new_flag_is_accepted_when_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["ask", "--new", "kayak"])

    assert result.exit_code == 0
    assert photo_lines(result.output)


def test_ask_answer_can_be_explained_when_source_id_is_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_db(tmp_path, monkeypatch, key_store)
    runner.invoke(app, ["ask", "kayak"])

    result = runner.invoke(app, ["explain", "answer", "1"])

    assert result.exit_code == 0
    assert "answer 1" in result.output

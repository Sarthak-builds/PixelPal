import asyncio
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore, make_jpeg, make_valid_aadhaar
from typer.testing import CliRunner

from pixelpal.cli import UnsupportedPlatformError, _default_opener, make_app
from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.writer import Writer
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import DocStage, EmbedImgStage, OcrStage, ThumbStage
from pixelpal.ingest.workers import run_stage
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import DocParams
from pixelpal.perception.ocr import FakeOcrEngine

PIN = "483920"
WRONG = "000000"
NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HMAC_KEY = b"test-hmac-key-not-a-secret"
NUMBER = make_valid_aadhaar("23456789012")
FRONT_NAME = "secret_card_front.jpg"
BACK_NAME = "secret_card_back.jpg"
FRONT = make_jpeg(taken="2026:11:14 18:30:05")
BACK = make_jpeg(taken="2026:11:14 18:31:05")


def spaced(number: str) -> str:
    return f"{number[:4]} {number[4:8]} {number[8:]}"


FRONT_LINES = ["SPECIMEN", "Government of India", "आधार", f"UID {spaced(NUMBER)}"]
BACK_LINES = ["SPECIMEN", "Unique Identification Authority", f"No {spaced(NUMBER)}", "Address"]


class FakeOpener:
    """Records the path it is asked to open. A fake, not a mock: it really keeps the paths."""

    def __init__(self) -> None:
        self.opened: list[Path] = []

    def __call__(self, path: Path) -> None:
        self.opened.append(path)


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PP_PIN_SCRYPT_N", "16")


class Cli:
    def __init__(self, tmp_path: Path, key_store: FakeKeyStore) -> None:
        self.tmp_path = tmp_path
        self.path = tmp_path / "PixelPal" / "pixelpal.db"
        self.key_store = key_store
        self.opener = FakeOpener()
        self.runner = CliRunner()
        hmac_store = FakeKeyStore()
        self.app: typer.Typer = make_app(
            lambda: key_store, hmac_store_factory=lambda: hmac_store, opener=self.opener
        )
        assert self.runner.invoke(self.app, ["init"]).exit_code == 0

    def invoke(self, *args: str, input: str | None = None) -> tuple[int, str]:
        result = self.runner.invoke(self.app, list(args), input=input)
        return result.exit_code, result.output

    def connect(self) -> sqlcipher3.Connection:
        assert self.key_store.key is not None
        return open_encrypted(self.path, self.key_store.key)

    def rows(self, sql: str) -> list[tuple[object, ...]]:
        conn = self.connect()
        try:
            return [tuple(r) for r in conn.execute(sql).fetchall()]
        finally:
            conn.close()

    def set_pin(self) -> None:
        assert self.invoke("pin", "set", input=f"{PIN}\n{PIN}\n")[0] == 0

    def index_cards(self) -> Path:
        """Index a front and a back of one card with the real stages. Returns the front path."""
        folder = self.tmp_path / "gallery"
        folder.mkdir()
        photos = {FRONT: (FRONT_NAME, FRONT_LINES), BACK: (BACK_NAME, BACK_LINES)}
        for data, (name, _) in photos.items():
            (folder / name).write_bytes(data)
            old = NOW.timestamp() - 3600
            os.utime(folder / name, (old, old))
        assert self.key_store.key is not None
        settings = Settings()
        with Writer(self.path, self.key_store.key) as writer:
            scan_folders([folder], writer, NOW)
            for stage in (
                ThumbStage(now=lambda: NOW, blur_radius=settings.thumb_blur_radius),
                EmbedImgStage(embedder=FakeEmbedder()),
                OcrStage(
                    FakeOcrEngine({d: lines for d, (_, lines) in photos.items()}),
                    HMAC_KEY,
                    3,
                    lambda: NOW,
                ),
                DocStage(
                    embedder=FakeEmbedder(),
                    prompt=settings.docs_prototype_prompt,
                    params=DocParams.from_settings(settings),
                    now=lambda: NOW,
                    blur_radius=settings.thumb_blur_radius,
                ),
            ):
                asyncio.run(run_stage(writer, stage, lambda: NOW))  # type: ignore[arg-type]
        return folder / FRONT_NAME


@pytest.fixture
def cli(tmp_path: Path, key_store: FakeKeyStore) -> Cli:
    return Cli(tmp_path, key_store)


def test_docs_lists_counts_only(cli: Cli) -> None:
    front = cli.index_cards()

    code, output = cli.invoke("docs")

    assert code == 0
    assert f"XXXX XXXX {NUMBER[-4:]}" in output
    assert "aadhaar" in output
    assert "photos=2" in output
    for secret in (NUMBER, str(front), FRONT_NAME, BACK_NAME, str(front.parent), "SPECIMEN"):
        assert secret not in output


def test_docs_says_none_when_no_document_exists(cli: Cli) -> None:
    code, output = cli.invoke("docs")

    assert code == 0
    assert "No documents." in output


def test_reveal_needs_pin_and_prints_no_path(cli: Cli) -> None:
    front = cli.index_cards()
    cli.set_pin()

    code, output = cli.invoke("doc", "reveal", "1", input=f"{PIN}\n")

    assert code == 0
    assert cli.opener.opened in ([front], [front.parent / BACK_NAME])  # first present photo
    for secret in (PIN, str(front.parent), FRONT_NAME, BACK_NAME):
        assert secret not in output
    assert cli.rows("select event, result_count, status from audit_log where event = 'reveal'") == [
        ("reveal", 1, "ok")
    ]


def test_reveal_refused_and_audited_when_pin_is_wrong(cli: Cli) -> None:
    cli.index_cards()
    cli.set_pin()

    code, output = cli.invoke("doc", "reveal", "1", input=f"{WRONG}\n")

    assert code == 1
    assert "wrong PIN. 4 tries left" in output
    assert cli.opener.opened == []
    assert cli.rows("select event, status, result_count from audit_log order by id") == [
        ("pin_set", "ok", 0),
        ("pin_failed", "wrong", 0),
        ("reveal", "refused", 0),
    ]


def test_reveal_refused_when_pin_is_locked_even_if_correct(cli: Cli) -> None:
    cli.index_cards()
    cli.set_pin()
    for _ in range(5):
        cli.invoke("doc", "reveal", "1", input=f"{WRONG}\n")

    code, output = cli.invoke("doc", "reveal", "1", input=f"{PIN}\n")

    assert code == 1
    assert "locked until" in output
    assert cli.opener.opened == []
    assert cli.rows("select count(*) from audit_log where status = 'locked'") == [(1,)]


def test_reveal_tells_to_set_pin_when_no_pin_exists(cli: Cli) -> None:
    cli.index_cards()

    code, output = cli.invoke("doc", "reveal", "1")

    assert code == 1
    assert "pp pin set" in output
    assert cli.opener.opened == []


def test_reveal_errors_before_asking_pin_when_document_is_unknown(cli: Cli) -> None:
    cli.set_pin()

    code, output = cli.invoke("doc", "reveal", "99")

    assert code == 1
    assert "no document 99" in output
    assert cli.rows("select count(*) from audit_log where event = 'reveal'") == [(0,)]


def test_reveal_refused_when_original_file_is_missing(cli: Cli) -> None:
    front = cli.index_cards()
    cli.set_pin()
    cli.connect().execute("update files set status = 'missing'").connection.commit()

    code, output = cli.invoke("doc", "reveal", "1", input=f"{PIN}\n")

    assert code == 1
    assert "not present" in output
    assert str(front) not in output
    assert cli.opener.opened == []
    assert cli.rows("select status, result_count from audit_log where event = 'reveal'") == [
        ("no_file", 0)
    ]


def test_doc_show_prints_masked_values_only(cli: Cli) -> None:
    front = cli.index_cards()

    code, output = cli.invoke("doc", "show", "1")

    assert code == 0
    assert "aadhaar" in output
    assert f"XXXX XXXX {NUMBER[-4:]}" in output
    assert "photos=2" in output
    assert "Government of India" in output  # the masked OCR text of the photos
    for secret in (NUMBER, spaced(NUMBER), str(front.parent), FRONT_NAME, BACK_NAME):
        assert secret not in output


def test_doc_show_errors_when_document_is_unknown(cli: Cli) -> None:
    code, output = cli.invoke("doc", "show", "99")

    assert code == 1
    assert "no document 99" in output


def test_db_holds_no_raw_number_after_doc_commands(cli: Cli) -> None:
    cli.index_cards()
    cli.set_pin()
    cli.invoke("docs")
    cli.invoke("doc", "show", "1")
    cli.invoke("doc", "reveal", "1", input=f"{PIN}\n")

    conn = cli.connect()
    try:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            try:
                data = conn.execute(f'select * from "{table}"').fetchall()
            except Exception:  # noqa: BLE001 - a virtual table may not be readable by a plain select
                continue
            for row in data:
                for value in row:
                    if isinstance(value, str):
                        assert NUMBER not in value.replace(" ", "").replace("-", "")
    finally:
        conn.close()
    assert NUMBER.encode() not in cli.path.read_bytes()


def test_default_opener_refuses_when_platform_is_not_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("sys.platform", "linux")

    with pytest.raises(UnsupportedPlatformError, match="Windows"):
        _default_opener(tmp_path / "x.jpg")

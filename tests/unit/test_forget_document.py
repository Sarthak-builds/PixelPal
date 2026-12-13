# ruff: noqa: F811 - the docs-test fixtures are imported and used by name
import os
from dataclasses import replace
from pathlib import Path

from conftest import make_jpeg
from tests.unit.test_doc_stage import (  # noqa: F401 - fixtures and helpers of the docs tests
    BACK,
    BACK_LINES,
    FRONT,
    FRONT_LINES,
    HMAC_KEY,
    NOW,
    NUMBER,
    db,
    index,
    make_doc_stage,
    rows,
    run,
    writer,
)

from pixelpal.config import Settings
from pixelpal.db.writer import Writer
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import EmbedImgStage, OcrStage, ThumbStage
from pixelpal.memory.forget import forget_document, physical_sweep
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.ocr import FakeOcrEngine

SECOND_CARD = make_jpeg(taken="2026:11:16 10:00:00")


def index_keyed(tmp_path: Path, writer: Writer, photo: bytes, lines: list[str]) -> None:
    """Index one new photo like `pp index`, with the docs stage able to read tombstones."""
    folder = tmp_path / "later"
    folder.mkdir()
    path = folder / "card.jpg"
    path.write_bytes(photo)
    old = NOW.timestamp() - 3600
    os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)
    blur = Settings().thumb_blur_radius
    run(writer, ThumbStage(now=lambda: NOW, blur_radius=blur))
    run(writer, EmbedImgStage(embedder=FakeEmbedder()))
    engine = FakeOcrEngine({photo: lines})
    run(writer, OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW))
    run(writer, replace(make_doc_stage(), hmac_key=lambda: HMAC_KEY))


def sweep(db: tuple[Path, str], writer: Writer, needles: list[str]) -> list[str]:
    return writer.submit(lambda conn: physical_sweep(conn, needles)).result()


def test_document_forget_removes_photos_and_number_when_document_forgotten(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES, BACK: BACK_LINES})
    (number_hmac,) = rows(db, "select number_hmac from documents")[0]
    masked = f"XXXX XXXX {NUMBER[-4:]}"
    assert sweep(db, writer, [str(number_hmac), masked]) != []  # control

    forget_document(writer, 1, hmac_key=HMAC_KEY, now=NOW)

    assert rows(db, "select count(*) from photos") == [(0,)]
    assert rows(db, "select count(*) from documents") == [(0,)]
    assert rows(db, "select count(*) from document_photos") == [(0,)]
    assert rows(db, "select count(*) from deletions") == [(3,)]  # two photos and the document
    assert sweep(db, writer, [str(number_hmac), masked]) == []


def test_docs_stage_makes_no_entity_when_document_tombstoned(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES})
    forget_document(writer, 1, hmac_key=HMAC_KEY, now=NOW)

    index_keyed(tmp_path, writer, SECOND_CARD, FRONT_LINES)

    assert rows(db, "select count(*) from documents") == [(0,)]
    assert rows(db, "select count(*) from doc_detections") == [(1,)]  # still seen as a card
    assert rows(db, "select blurred from thumbnails") == [(1,)]  # and still blurred

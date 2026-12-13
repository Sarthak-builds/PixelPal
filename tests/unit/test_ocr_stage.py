import asyncio
import logging
import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore, make_jpeg, make_valid_aadhaar

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import OCR_MODEL_ID, STAGE_OCR, enqueue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import OcrStage
from pixelpal.ingest.workers import run_stage
from pixelpal.perception.id_docs import verhoeff_valid
from pixelpal.perception.ocr import FakeOcrEngine

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HMAC_KEY = b"test-hmac-key-not-a-secret"


@pytest.fixture
def db(tmp_path: Path) -> tuple[Path, str]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    return db_path, store.key


@pytest.fixture
def writer(db: tuple[Path, str]) -> Iterator[Writer]:
    with Writer(*db) as active:
        yield active


def add_photos(tmp_path: Path, writer: Writer, photos: dict[str, bytes]) -> None:
    """Scan the photos, then queue one OCR job for each (the scanner does not queue OCR yet)."""
    folder = tmp_path / "photos"
    folder.mkdir()
    for name, data in photos.items():
        path = folder / name
        path.write_bytes(data)
        old = NOW.timestamp() - 3600
        os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)

    def queue(conn: sqlcipher3.Connection) -> None:
        for (content_hash,) in conn.execute("select content_hash from photos").fetchall():
            enqueue(conn, content_hash, STAGE_OCR, OCR_MODEL_ID, NOW)

    writer.submit(queue).result()


def run_ocr(writer: Writer, engine: FakeOcrEngine, min_boxes: int = 3) -> int:
    stage = OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=min_boxes, now=lambda: NOW)
    return asyncio.run(run_stage(writer, stage, lambda: NOW)).done


def rows(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def spaced(number: str) -> str:
    return f"{number[:4]} {number[4:8]} {number[8:]}"


def test_only_masked_text_stored(
    tmp_path: Path,
    db: tuple[Path, str],
    writer: Writer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    number = make_valid_aadhaar("23456789012")
    image = make_jpeg(taken="2026:11:14 18:30:05")
    lines = ["SPECIMEN", "Asha Rao", f"UID {spaced(number)}", "भारत सरकार"]
    add_photos(tmp_path, writer, {"card.jpg": image})

    with caplog.at_level(logging.DEBUG):
        assert run_ocr(writer, FakeOcrEngine({image: lines})) == 1

    stored = rows(db, "select text_masked, language, engine, model_id from photo_text")
    assert len(stored) == 1
    text, language, engine, model_id = stored[0]
    assert isinstance(text, str)
    assert f"XXXX XXXX {number[-4:]}" in text
    assert number not in text.replace(" ", "")
    assert "भारत सरकार" in text  # ordinary text is kept
    assert (language, engine, model_id) == ("en,hi", "fake", OCR_MODEL_ID)
    assert number not in caplog.text.replace(" ", "")


def test_nothing_stored_when_photo_has_too_few_text_boxes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05")
    add_photos(tmp_path, writer, {"beach.jpg": image})
    engine = FakeOcrEngine({image: ["sign"]})

    assert run_ocr(writer, engine) == 1  # the job is done, it just found no text worth reading

    assert rows(db, "select count(*) from photo_text") == [(0,)]
    assert engine.recognise_calls == 0


def test_text_replaced_when_stage_runs_again_for_same_photo(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05")
    add_photos(tmp_path, writer, {"a.jpg": image})
    run_ocr(writer, FakeOcrEngine({image: ["goa", "beach", "chai"]}))
    writer.submit(lambda c: c.execute("update jobs set status = 'pending'")).result()

    run_ocr(writer, FakeOcrEngine({image: ["train", "ticket", "delhi"]}))

    assert rows(db, "select text_masked from photo_text") == [("train ticket delhi",)]
    hits = rows(db, "select rowid from fts_photo_text where fts_photo_text match 'goa'")
    assert hits == []  # the FTS index followed the update


def test_no_unmasked_valid_number_in_database_when_cards_are_indexed(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    a, b, c = (make_valid_aadhaar(p) for p in ("23456789012", "34567890123", "45678901234"))
    noisy = a.replace("0", "O").replace("1", "I", 1)
    cards = {
        make_jpeg(taken="2026:11:14 18:30:05"): [
            "SPECIMEN",
            f"UID {spaced(a)}",
            f"No {b}",
            "ABCDE1234F",
        ],
        make_jpeg(taken="2026:11:15 18:30:05"): [
            "SPECIMEN",
            f"ref 7{c}",
            f"ref {c}77",
            f"id {spaced(noisy)}",
        ],
        make_jpeg(taken="2026:11:16 18:30:05"): ["SPECIMEN", "a-b-c", f"{b[:4]}-{b[4:8]}-{b[8:]}"],
    }
    add_photos(tmp_path, writer, {f"{i}.jpg": image for i, image in enumerate(cards)})

    assert run_ocr(writer, FakeOcrEngine(cards)) == 3

    assert rows(db, "select count(*) from photo_text") == [(3,)]
    assert find_valid_numbers(db, writer) == []


def test_id_detection_stored_without_raw_number(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    number = make_valid_aadhaar("23456789012")
    image = make_jpeg(taken="2026:11:14 18:30:05")
    lines = ["SPECIMEN", f"UID {spaced(number)}", "ABCDE1234F"]
    add_photos(tmp_path, writer, {"card.jpg": image})

    run_ocr(writer, FakeOcrEngine({image: lines}))

    stored = rows(db, "select kind, masked_number, number_hmac from id_detections order by kind")
    assert [(kind, masked) for kind, masked, _ in stored] == [
        ("aadhaar", f"XXXX XXXX {number[-4:]}"),
        ("pan", "XXXXXX234F"),
    ]
    assert all(re.fullmatch(r"[0-9a-f]{64}", str(tag)) for *_, tag in stored)
    assert find_valid_numbers(db, writer) == []  # all tables, shadow tables and the -wal file


def test_id_detections_replaced_when_stage_runs_again_for_same_photo(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    number = make_valid_aadhaar("23456789012")
    image = make_jpeg(taken="2026:11:14 18:30:05")
    add_photos(tmp_path, writer, {"card.jpg": image})
    run_ocr(writer, FakeOcrEngine({image: ["SPECIMEN", f"UID {spaced(number)}", "x"]}))
    writer.submit(lambda c: c.execute("update jobs set status = 'pending'")).result()

    run_ocr(writer, FakeOcrEngine({image: ["train", "ticket", "delhi"]}))

    assert rows(db, "select count(*) from id_detections") == [(0,)]


def find_valid_numbers(db: tuple[Path, str], writer: Writer) -> list[str]:
    """Where a valid 12-digit window was found. Names the place, never the number."""
    writer.submit(lambda c: c.execute("pragma wal_checkpoint(passive)")).result()
    found: list[str] = []
    conn = open_encrypted(*db)
    try:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            for row in conn.execute(f'select * from "{table}"').fetchall():  # noqa: S608
                found += [table for value in row if has_valid_window(to_text(value))]
    finally:
        conn.close()
    path = db[0]
    for file in (path, path.with_name(path.name + "-wal")):
        if file.exists() and has_valid_window(file.read_bytes().decode("latin-1")):
            found.append(file.name)
    return found


def to_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return str(value)


def has_valid_window(text: str) -> bool:
    if re.fullmatch(r"[0-9a-f]{64}", text):
        return False  # a content hash: hex, not a number
    compact = re.sub(r"(?<=\d)[ -](?=\d)", "", text)
    return any(
        verhoeff_valid(run[i : i + 12])
        for run in re.findall(r"\d{12,}", compact)
        for i in range(len(run) - 11)
    )

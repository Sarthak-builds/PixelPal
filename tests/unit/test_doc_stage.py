import asyncio
import os
import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import FakeKeyStore, make_jpeg, make_valid_aadhaar

from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import DocStage, EmbedImgStage, OcrStage
from pixelpal.ingest.workers import StageReport, run_stage
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import DocParams
from pixelpal.perception.ocr import FakeOcrEngine

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HMAC_KEY = b"test-hmac-key-not-a-secret"
NUMBER = make_valid_aadhaar("23456789012")
FRONT = make_jpeg(taken="2026:11:14 18:30:05")
BACK = make_jpeg(taken="2026:11:14 18:31:05")
BEACH = make_jpeg(taken="2026:11:15 09:00:00")


def spaced(number: str) -> str:
    return f"{number[:4]} {number[4:8]} {number[8:]}"


FRONT_LINES = ["SPECIMEN", "Government of India", "आधार", f"UID {spaced(NUMBER)}"]
BACK_LINES = ["SPECIMEN", "Unique Identification Authority", f"No {spaced(NUMBER)}", "Address"]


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


def run(writer: Writer, stage: OcrStage | DocStage | EmbedImgStage) -> StageReport:
    return asyncio.run(run_stage(writer, stage, lambda: NOW))  # type: ignore[arg-type]


def index(
    tmp_path: Path,
    writer: Writer,
    photos: dict[bytes, list[str]],
    params: DocParams | None = None,
) -> StageReport:
    """Scan the photos, then run the stages in the order of `pp index`: embed_img, ocr, docs."""
    folder = tmp_path / "photos"
    folder.mkdir(exist_ok=True)
    for i, data in enumerate(photos):
        path = folder / f"{i}.jpg"
        path.write_bytes(data)
        old = NOW.timestamp() - 3600
        os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)
    run(writer, EmbedImgStage(embedder=FakeEmbedder()))
    engine = FakeOcrEngine(photos)
    run(writer, OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW))
    return run(writer, make_doc_stage(params))


def make_doc_stage(params: DocParams | None = None) -> DocStage:
    settings = Settings()
    return DocStage(
        embedder=FakeEmbedder(),
        prompt=settings.docs_prototype_prompt,
        params=params or DocParams.from_settings(settings),
        now=lambda: NOW,
        blur_radius=settings.thumb_blur_radius,
    )


def rows(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_aadhaar_card_detected_when_keywords_and_number_present(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    report = index(tmp_path, writer, {FRONT: FRONT_LINES})

    assert report.done == 1
    detections = rows(db, "select doc_type, masked_number, signals from doc_detections")
    assert len(detections) == 1
    doc_type, masked, signals = detections[0]
    assert (doc_type, masked) == ("aadhaar", f"XXXX XXXX {NUMBER[-4:]}")
    assert "number:aadhaar" in str(signals)
    assert rows(db, "select doc_type from documents") == [("aadhaar",)]
    assert rows(db, "select count(*) from document_photos") == [(1,)]


def test_front_and_back_share_one_entity(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES, BACK: BACK_LINES})

    assert rows(db, "select count(*) from doc_detections where doc_type = 'aadhaar'") == [(2,)]
    assert rows(db, "select count(*) from documents") == [(1,)]
    assert rows(db, "select count(*) from document_photos") == [(2,)]


def test_no_entity_when_no_number(tmp_path: Path, db: tuple[Path, str], writer: Writer) -> None:
    lines = ["SPECIMEN", "Aadhaar", "UIDAI", "Address"]  # two keywords, no number

    index(tmp_path, writer, {FRONT: lines})

    assert rows(db, "select doc_type, masked_number, number_hmac from doc_detections") == [
        ("other", None, None)
    ]
    assert rows(db, "select count(*) from documents") == [(0,)]


def test_typed_detection_has_no_entity_when_image_lifts_keywords_without_number(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    params = replace(DocParams.from_settings(Settings()), image_sim_min=-1.0)  # image always fits
    lines = ["SPECIMEN", "Aadhaar", "UIDAI", "Address"]

    index(tmp_path, writer, {FRONT: lines}, params)

    assert rows(db, "select doc_type, number_hmac from doc_detections") == [("aadhaar", None)]
    assert rows(db, "select count(*) from documents") == [(0,)]


def test_no_row_when_photo_has_no_document_signal(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    report = index(tmp_path, writer, {BEACH: ["goa", "beach", "chai", "sunset"]})

    assert report.done == 1  # checked: the job is done, and it stores no row
    assert rows(db, "select count(*) from doc_detections") == [(0,)]
    assert rows(db, "select count(*) from documents") == [(0,)]


def test_job_waits_when_photo_has_no_text(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    report = index(tmp_path, writer, {BEACH: ["sign"]})  # too few boxes: no text stored

    assert (report.done, report.no_file) == (0, 1)
    assert rows(db, "select status from jobs where stage = 'docs'") == [("pending",)]


def test_rerun_changes_nothing_when_input_is_the_same(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES, BACK: BACK_LINES})
    before = [
        rows(db, f"select * from {t} order by 1, 2")
        for t in ("doc_detections", "documents", "document_photos")
    ]
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'docs'")
    ).result()

    report = run(writer, make_doc_stage())

    assert report.done == 2
    after = [
        rows(db, f"select * from {t} order by 1, 2")
        for t in ("doc_detections", "documents", "document_photos")
    ]
    assert after == before


def test_link_removed_when_rerun_finds_no_document(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES})
    # What a changed OCR result looks like: new text and no number found.
    writer.submit(
        lambda c: c.execute("update photo_text set text_masked = 'beach goa sunset'")
    ).result()
    writer.submit(lambda c: c.execute("delete from id_detections")).result()
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'docs'")
    ).result()

    run(writer, make_doc_stage())

    assert rows(db, "select count(*) from doc_detections") == [(0,)]
    assert rows(db, "select count(*) from document_photos") == [(0,)]
    assert rows(db, "select count(*) from documents") == [(0,)]  # no photo left: no entity


def test_db_sweep_finds_no_raw_number_when_docs_stage_has_run(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES, BACK: BACK_LINES})
    writer.close()

    conn = open_encrypted(*db)
    try:
        found = 0
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            try:
                data = conn.execute(f'select * from "{table}"').fetchall()
            except Exception:  # noqa: BLE001 - a virtual table may not be readable by a plain select
                continue
            for row in data:
                for value in row:
                    if isinstance(value, str):
                        found += NUMBER in re.sub(r"[ -]", "", value)
    finally:
        conn.close()
    assert found == 0
    assert NUMBER.encode() not in db[0].read_bytes()  # the file is encrypted: no plain digits


def test_docs_job_requeued_when_ocr_text_changes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES})
    assert rows(db, "select status from jobs where stage = 'docs'") == [("done",)]
    changed = ["SPECIMEN", "Government of India", "Address", "Other line"]

    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'ocr'")
    ).result()
    run(writer, OcrStage(FakeOcrEngine({FRONT: changed}), HMAC_KEY, 3, lambda: NOW))

    assert rows(db, "select status from jobs where stage = 'docs'") == [("pending",)]


def test_job_waits_when_image_vector_is_missing(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    folder = tmp_path / "photos"
    folder.mkdir()
    path = folder / "0.jpg"
    path.write_bytes(FRONT)
    os.utime(path, (NOW.timestamp() - 3600, NOW.timestamp() - 3600))
    scan_folders([folder], writer, NOW)
    engine = FakeOcrEngine({FRONT: FRONT_LINES})
    run(writer, OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW))

    waiting = run(writer, make_doc_stage())  # text exists, the image vector does not

    assert (waiting.done, waiting.no_file) == (0, 1)
    assert rows(db, "select status from jobs where stage = 'docs'") == [("pending",)]
    assert rows(db, "select count(*) from doc_detections") == [(0,)]
    run(writer, EmbedImgStage(embedder=FakeEmbedder()))
    assert run(writer, make_doc_stage()).done == 1


def test_stale_text_and_detection_removed_when_rerun_finds_too_few_boxes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES})
    assert rows(db, "select count(*) from doc_detections") == [(1,)]
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'ocr'")
    ).result()

    run(writer, OcrStage(FakeOcrEngine({FRONT: ["sign"]}), HMAC_KEY, 3, lambda: NOW))

    for table in ("photo_text", "id_detections", "vec_txt_eg2_768", "doc_detections"):
        assert rows(db, f"select count(*) from {table}") == [(0,)], table
    assert rows(db, "select count(*) from document_photos") == [(0,)]
    assert rows(db, "select count(*) from documents") == [(0,)]


def test_photo_without_text_stays_untouched_when_rerun_finds_too_few_boxes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {BEACH: ["sign"]})
    before = rows(db, "select content_hash, stage, status, attempts from jobs order by 1, 2")
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'ocr'")
    ).result()

    run(writer, OcrStage(FakeOcrEngine({BEACH: ["sign"]}), HMAC_KEY, 3, lambda: NOW))

    after = rows(db, "select content_hash, stage, status, attempts from jobs order by 1, 2")
    assert [r for r in after if r[1] != "ocr"] == [r for r in before if r[1] != "ocr"]
    assert rows(db, "select count(*) from photo_text") == [(0,)]


def test_docs_job_requeued_when_text_is_same_but_detections_differ(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {FRONT: FRONT_LINES})
    # What a change in the masking code looks like: the same text, other stored detections.
    writer.submit(
        lambda c: c.execute("update id_detections set masked_number = 'old mask'")
    ).result()
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'ocr'")
    ).result()
    assert rows(db, "select status from jobs where stage = 'docs'") == [("done",)]

    run(writer, OcrStage(FakeOcrEngine({FRONT: FRONT_LINES}), HMAC_KEY, 3, lambda: NOW))

    assert rows(db, "select status from jobs where stage = 'docs'") == [("pending",)]
    assert rows(db, "select masked_number from id_detections") == [(f"XXXX XXXX {NUMBER[-4:]}",)]

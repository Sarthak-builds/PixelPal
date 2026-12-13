import asyncio
import hashlib
import io
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
from conftest import FakeKeyStore, make_valid_aadhaar
from PIL import Image

from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import DOCS_MODEL_ID, STAGE_DOCS, STAGE_THUMB, THUMB_MODEL_ID, requeue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import DocStage, EmbedImgStage, OcrStage, ThumbStage
from pixelpal.ingest.workers import run_stage
from pixelpal.memory.sensitive import restore_sharp_thumbnail
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import DocParams
from pixelpal.perception.ocr import FakeOcrEngine
from pixelpal.perception.thumbs import make_thumbnail

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HMAC_KEY = b"test-hmac-key-not-a-secret"
NUMBER = make_valid_aadhaar("23456789012")
SHARP_RATIO = 0.1  # a blurred thumbnail keeps far less than a tenth of the sharp detail


def textured_jpeg(seed: int) -> bytes:
    """Noise has detail everywhere, so blur is easy to measure. Each seed is a new photo."""
    pixels = np.random.default_rng(seed).integers(0, 256, size=(300, 400, 3), dtype=np.uint8)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, "JPEG", quality=95)
    return out.getvalue()


def detail(jpeg: bytes) -> float:
    """Variance of the Laplacian of the grey image: high for sharp, low for blurred."""
    grey = np.asarray(Image.open(io.BytesIO(jpeg)).convert("L"), dtype=np.float64)
    lap = (
        -4 * grey[1:-1, 1:-1] + grey[:-2, 1:-1] + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:]
    )
    return float(lap.var())


def spaced(number: str) -> str:
    return f"{number[:4]} {number[4:8]} {number[8:]}"


CARD = textured_jpeg(1)
BEACH = textured_jpeg(2)
CARD_LINES = ["SPECIMEN", "Government of India", "आधार", f"UID {spaced(NUMBER)}"]
CARD_LINES_WITHOUT_NUMBER = ["SPECIMEN", "Government of India", "notes", "shopping"]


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


def run(writer: Writer, stage: object) -> None:
    asyncio.run(run_stage(writer, stage, lambda: NOW))  # type: ignore[arg-type]


def make_doc_stage() -> DocStage:
    settings = Settings()
    return DocStage(
        embedder=FakeEmbedder(),
        prompt=settings.docs_prototype_prompt,
        params=DocParams.from_settings(settings),
        blur_radius=settings.thumb_blur_radius,
        now=lambda: NOW,
    )


def index(tmp_path: Path, writer: Writer, photos: dict[bytes, list[str]]) -> None:
    """Scan, then the stages in the order of `pp index`: thumb, embed_img, ocr, docs."""
    folder = tmp_path / "photos"
    folder.mkdir(exist_ok=True)
    for i, data in enumerate(photos):
        path = folder / f"{i}.jpg"
        path.write_bytes(data)
        old = NOW.timestamp() - 3600
        os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)
    run(writer, ThumbStage(now=lambda: NOW, blur_radius=Settings().thumb_blur_radius))
    run(writer, EmbedImgStage(embedder=FakeEmbedder()))
    ocr = OcrStage(engine=FakeOcrEngine(photos), hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW)
    run(writer, ocr)
    run(writer, make_doc_stage())


def thumbs(db: tuple[Path, str]) -> dict[str, tuple[bytes, int]]:
    """Content hash to (jpeg, blurred flag)."""
    conn = open_encrypted(*db)
    try:
        rows = conn.execute("select content_hash, jpeg, blurred from thumbnails").fetchall()
        return {r[0]: (bytes(r[1]), int(r[2])) for r in rows}
    finally:
        conn.close()


def thumb_of(db: tuple[Path, str], original: bytes) -> tuple[bytes, int]:
    return thumbs(db)[hashlib.sha256(original).hexdigest()]


def test_document_photo_gets_blurred_thumbnail(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {CARD: CARD_LINES, BEACH: ["sea"]})

    card_jpeg, card_blurred = thumb_of(db, CARD)
    beach_jpeg, beach_blurred = thumb_of(db, BEACH)
    sharp = make_thumbnail(CARD)
    assert detail(card_jpeg) < detail(sharp) * SHARP_RATIO
    assert Image.open(io.BytesIO(card_jpeg)).size == Image.open(io.BytesIO(sharp)).size
    assert len(Image.open(io.BytesIO(card_jpeg)).getexif()) == 0
    assert card_blurred == 1
    # A plain photo keeps its sharp thumbnail.
    assert beach_jpeg == make_thumbnail(BEACH)
    assert beach_blurred == 0


def test_thumb_stage_keeps_blur_when_rerun(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {CARD: CARD_LINES})
    first, _ = thumb_of(db, CARD)

    writer.submit(
        lambda c: requeue(c, hashlib.sha256(CARD).hexdigest(), STAGE_THUMB, THUMB_MODEL_ID, NOW)
    ).result()
    run(writer, ThumbStage(now=lambda: NOW, blur_radius=Settings().thumb_blur_radius))

    again, blurred = thumb_of(db, CARD)
    assert blurred == 1
    assert detail(again) < detail(make_thumbnail(CARD)) * SHARP_RATIO
    assert abs(detail(again) - detail(first)) < detail(first) * 0.5 + 1  # still the same kind


def test_sharp_thumbnail_returns_when_detection_is_removed(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {CARD: CARD_LINES})
    card_hash = hashlib.sha256(CARD).hexdigest()

    def text_changed(conn: sqlcipher3.Connection) -> None:
        conn.execute(
            "update photo_text set text_masked = 'sea' where content_hash = ?", (card_hash,)
        )
        conn.execute("delete from id_detections where content_hash = ?", (card_hash,))
        requeue(conn, card_hash, STAGE_DOCS, DOCS_MODEL_ID, NOW)

    writer.submit(text_changed).result()
    run(writer, make_doc_stage())
    run(writer, ThumbStage(now=lambda: NOW, blur_radius=Settings().thumb_blur_radius))

    jpeg, blurred = thumb_of(db, CARD)
    assert blurred == 0
    assert jpeg == make_thumbnail(CARD)


def test_restore_reports_true_when_stored_thumbnail_is_blurred(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    index(tmp_path, writer, {CARD: CARD_LINES, BEACH: ["sea"]})
    card_hash, beach_hash = hashlib.sha256(CARD).hexdigest(), hashlib.sha256(BEACH).hexdigest()

    results = writer.submit(
        lambda c: (
            restore_sharp_thumbnail(c, card_hash),
            restore_sharp_thumbnail(c, beach_hash),
            restore_sharp_thumbnail(c, "0" * 64),
        )
    ).result()

    assert results == (True, False, False)  # blurred, sharp, no thumbnail


def test_blur_radius_is_required_when_stage_is_built() -> None:
    # One source of truth: `Settings.thumb_blur_radius`. A stage has no start value of its own.
    with pytest.raises(TypeError):
        ThumbStage(now=lambda: NOW)  # type: ignore[call-arg]
    settings = Settings()
    with pytest.raises(TypeError):
        DocStage(  # type: ignore[call-arg]
            embedder=FakeEmbedder(),
            prompt=settings.docs_prototype_prompt,
            params=DocParams.from_settings(settings),
            now=lambda: NOW,
        )

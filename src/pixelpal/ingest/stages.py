"""The stages the worker can run: `exif`, `thumb`, `embed_img`, `ocr` and `embed_txt`."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.ingest.jobs import (
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    OCR_MODEL_ID,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_OCR,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    enqueue,
)
from pixelpal.ingest.workers import SourceFile
from pixelpal.perception.embedder import Embedder
from pixelpal.perception.exif_tags import read_exif_tags
from pixelpal.perception.exif_time import ResolvedTime, resolve_time
from pixelpal.perception.masking import MaskedText, mask_ids
from pixelpal.perception.ocr import OcrEngine, read_text
from pixelpal.perception.thumbs import THUMB_SIZE, make_thumbnail
from pixelpal.times import utc_text


@dataclass(frozen=True)
class ExifStage:
    """When was this photo taken? Reads EXIF from the bytes, then `resolve_time` (ADR 0008)."""

    home_tz: str
    name: str = STAGE_EXIF
    model_id: str = EXIF_MODEL_ID

    def compute(self, source: SourceFile) -> ResolvedTime:
        return resolve_time(
            filename=source.path.name,
            exif=read_exif_tags(source.data),
            mtime_utc=source.mtime_utc,
            home_tz=self.home_tz,
        )

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: ResolvedTime) -> None:
        conn.execute(
            load_sql("internal/update_photo_time.sql"),
            (utc_text(result.taken_at_utc), result.time_source, result.confidence, content_hash),
        )


@dataclass(frozen=True)
class ThumbStage:
    """A 256 px JPEG thumbnail, stored in the database without EXIF (ADR 0007)."""

    now: Callable[[], datetime]
    name: str = STAGE_THUMB
    model_id: str = THUMB_MODEL_ID

    def compute(self, source: SourceFile) -> bytes:
        return make_thumbnail(source.data)

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: bytes) -> None:
        conn.execute(
            load_sql("internal/upsert_thumbnail.sql"),
            (content_hash, THUMB_SIZE, result, utc_text(self.now())),
        )


@dataclass(frozen=True)
class OcrStage:
    """Text in the photo, masked before it leaves `compute` (ADR 0001, 0009).

    The gate may find too little text: the result is then None and nothing is stored. The raw
    OCR lines live only inside `compute`. They are never logged and never reach `save`.
    """

    engine: OcrEngine
    hmac_key: bytes
    min_boxes: int
    now: Callable[[], datetime]
    name: str = STAGE_OCR
    model_id: str = OCR_MODEL_ID

    def compute(self, source: SourceFile) -> MaskedText | None:
        lines = read_text(self.engine, source.data, min_boxes=self.min_boxes)
        if not lines:
            return None
        # A space, not a newline: a number split over two boxes is still masked.
        return mask_ids(" ".join(lines), hmac_key=self.hmac_key)

    def save(
        self, conn: sqlcipher3.Connection, content_hash: str, result: MaskedText | None
    ) -> None:
        if result is None:
            return
        # The text exists now, so its vector can be made. Same transaction as the text.
        enqueue(conn, content_hash, STAGE_EMBED_TXT, EMBED_MODEL_ID, self.now())
        conn.execute(
            load_sql("internal/upsert_photo_text.sql"),
            (
                content_hash,
                result.text,
                self.engine.languages,
                self.engine.name,
                self.model_id,
                utc_text(self.now()),
            ),
        )


def _taken_year(conn: sqlcipher3.Connection, content_hash: str) -> int:
    row = conn.execute(load_sql("internal/select_taken_year.sql"), (content_hash,)).fetchone()
    return int(row[0]) if row is not None else 0


@dataclass(frozen=True)
class EmbedImgStage:
    """The image vector, stored with the photo year so a year filter runs inside the KNN."""

    embedder: Embedder
    name: str = STAGE_EMBED_IMG
    model_id: str = EMBED_MODEL_ID

    def compute(self, source: SourceFile) -> bytes:
        return bytes(self.embedder.embed_images([source.data])[0].tobytes())

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: bytes) -> None:
        conn.execute(load_sql("internal/delete_vec_img.sql"), (content_hash,))
        year = _taken_year(conn, content_hash)
        conn.execute(load_sql("internal/insert_vec_img.sql"), (content_hash, year, result))


@dataclass(frozen=True)
class EmbedTxtStage:
    """The vector of the masked OCR text, with the document prefix.

    It reads the stored text, not the file: `needs_text` tells the worker to hand over the text
    as `source.data`. With no stored text the job waits, unchanged.
    """

    embedder: Embedder
    name: str = STAGE_EMBED_TXT
    model_id: str = EMBED_MODEL_ID
    needs_text: bool = True

    def compute(self, source: SourceFile) -> bytes:
        text = source.data.decode("utf-8")
        return bytes(self.embedder.embed_documents([text])[0].tobytes())

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: bytes) -> None:
        conn.execute(load_sql("internal/delete_vec_txt.sql"), (content_hash,))
        year = _taken_year(conn, content_hash)
        conn.execute(load_sql("internal/insert_vec_txt.sql"), (content_hash, year, result))

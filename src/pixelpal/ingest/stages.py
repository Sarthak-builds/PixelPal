"""The stages the worker can run: `exif`, `thumb`, `embed_img`, `faces`, `ocr` and `embed_txt`."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.ingest.jobs import (
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    FACES_MODEL_ID,
    OCR_MODEL_ID,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    enqueue,
    requeue,
)
from pixelpal.ingest.workers import SourceFile
from pixelpal.perception.embedder import Embedder
from pixelpal.perception.exif_tags import read_exif_tags
from pixelpal.perception.exif_time import ResolvedTime, resolve_time
from pixelpal.perception.faces import FaceDetector, FaceEmbedder, FaceParams, FoundFace, find_faces
from pixelpal.perception.masking import MaskedText, mask_ids
from pixelpal.perception.ocr import OcrEngine, read_text
from pixelpal.perception.thumbs import THUMB_SIZE, make_thumbnail
from pixelpal.times import utc_text

log = logging.getLogger("pixelpal.ingest")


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
        # The text is new or changed, so its vector is made or rebuilt. Same transaction as the
        # text. Unchanged text keeps its vector: no job, so a re-run of OCR costs no embedding.
        old = conn.execute(load_sql("internal/select_photo_text.sql"), (content_hash,)).fetchone()
        if old is None or old[0] != result.text:
            requeue(conn, content_hash, STAGE_EMBED_TXT, EMBED_MODEL_ID, self.now())
        else:
            enqueue(conn, content_hash, STAGE_EMBED_TXT, EMBED_MODEL_ID, self.now())
        stamp = utc_text(self.now())
        conn.execute(load_sql("internal/delete_id_detections.sql"), (content_hash,))
        for d in result.detections:
            conn.execute(
                load_sql("internal/insert_id_detection.sql"),
                (content_hash, d.kind, d.masked, d.hmac_hex, stamp),
            )
        conn.execute(
            load_sql("internal/upsert_photo_text.sql"),
            (
                content_hash,
                result.text,
                self.engine.languages,
                self.engine.name,
                self.model_id,
                stamp,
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
class FaceStage:
    """Faces in the photo: boxes, crops and vectors. Small faces are stored but not clustered.

    Face crops and vectors are personal data. They are never logged. Running again replaces the
    rows of the photo, so the result is the same (idempotent).

    A re-run keeps each person link whose `face_index` is found again, user links too: the same
    file gives the same faces in the same order. A link whose face is gone is deleted with its
    exemplar, so no link points at a missing face. The owner's choice stays in `corrections`.
    """

    detector: FaceDetector
    embedder: FaceEmbedder
    params: FaceParams
    now: Callable[[], datetime]
    name: str = STAGE_FACES
    model_id: str = FACES_MODEL_ID

    def compute(self, source: SourceFile) -> list[FoundFace]:
        return find_faces(self.detector, self.embedder, source.data, self.params)

    def _drop_links_of_removed_faces(
        self, conn: sqlcipher3.Connection, content_hash: str, result: list[FoundFace]
    ) -> None:
        sql = load_sql("internal/select_face_indexes.sql")
        old = {int(r[0]) for r in conn.execute(sql, (content_hash,)).fetchall()}
        removed = old - {face.face_index for face in result}
        for index in sorted(removed):
            conn.execute(load_sql("internal/delete_face_assignment.sql"), (content_hash, index))
            conn.execute(
                load_sql("internal/delete_face_exemplars.sql"), (f"{content_hash}:{index}",)
            )
        if removed:
            log.warning("face re-run removed faces", extra={"removed": len(removed)})

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: list[FoundFace]) -> None:
        self._drop_links_of_removed_faces(conn, content_hash, result)
        keys = conn.execute(load_sql("internal/select_face_keys.sql"), (content_hash,)).fetchall()
        for (key,) in keys:
            conn.execute(load_sql("internal/delete_vec_face.sql"), (key,))
        conn.execute(load_sql("internal/delete_faces.sql"), (content_hash,))
        stamp = utc_text(self.now())
        for face in result:
            conn.execute(
                load_sql("internal/insert_face.sql"),
                (
                    content_hash,
                    face.face_index,
                    face.x,
                    face.y,
                    face.w,
                    face.h,
                    face.score,
                    face.size,
                    face.quality,
                    int(face.clustered),
                    face.crop_jpeg,
                    stamp,
                    self.model_id,
                ),
            )
            conn.execute(
                load_sql("internal/insert_vec_face.sql"),
                (
                    f"{content_hash}:{face.face_index}",
                    int(face.clustered),
                    face.embedding.tobytes(),
                ),
            )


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

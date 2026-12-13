"""Stages the worker can run: exif, thumb, embed_img, faces, ocr, docs, places, embed_txt."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
import sqlcipher3

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.db.tombstones import has_tombstones, is_forgotten
from pixelpal.ingest.jobs import (
    DOCS_MODEL_ID,
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    FACES_MODEL_ID,
    OCR_MODEL_ID,
    PLACES_MODEL_ID,
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    enqueue,
    requeue,
)
from pixelpal.ingest.workers import SourceFile
from pixelpal.memory.corrections import reapply_photo_place_conn
from pixelpal.memory.documents import link_photo, unlink_photo
from pixelpal.memory.places_fuse import (
    PlaceChoice,
    PlaceScoringConfig,
    ScoredInput,
    choose_place,
    score_candidate,
)
from pixelpal.memory.sensitive import blur_stored_thumbnail, restore_sharp_thumbnail, save_thumbnail
from pixelpal.perception.embedder import Embedder
from pixelpal.perception.exif_tags import read_exif_tags
from pixelpal.perception.exif_time import ResolvedTime, resolve_time
from pixelpal.perception.faces import FaceDetector, FaceEmbedder, FaceParams, FoundFace, find_faces
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.geo_tags import GeoTags, read_geo_tags
from pixelpal.perception.id_docs import DocParams, IdDetection, classify_document
from pixelpal.perception.masking import MaskedText, mask_ids
from pixelpal.perception.ocr import OcrEngine, read_text
from pixelpal.perception.places import (
    PlaceCandidate,
    ReferenceData,
    lookup_locality,
    lookup_places,
)
from pixelpal.perception.thumbs import THUMB_SIZE, make_thumbnail
from pixelpal.times import utc_text

log = logging.getLogger("pixelpal.ingest")


@dataclass(frozen=True)
class ExifResult:
    """Time (ADR 0008) and geo tags (ADR 0018) of one photo."""

    time: ResolvedTime
    geo: GeoTags


@dataclass(frozen=True)
class ExifStage:
    """When and where was this photo taken? Reads EXIF from the bytes (ADR 0008, 0018)."""

    home_tz: str
    name: str = STAGE_EXIF
    model_id: str = EXIF_MODEL_ID
    now: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731 - a default clock

    def compute(self, source: SourceFile) -> ExifResult:
        time = resolve_time(
            filename=source.path.name,
            exif=read_exif_tags(source.data),
            mtime_utc=source.mtime_utc,
            home_tz=self.home_tz,
        )
        return ExifResult(time=time, geo=read_geo_tags(source.data))

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: ExifResult) -> None:
        time, geo = result.time, result.geo
        old = conn.execute(load_sql("internal/select_photo_gps.sql"), (content_hash,)).fetchone()
        if old is not None and tuple(old) != (geo.lat, geo.lon):
            # Another point: the place chosen from the old one is stale.
            requeue(conn, content_hash, STAGE_PLACES, PLACES_MODEL_ID, self.now())
        conn.execute(
            load_sql("internal/update_photo_time.sql"),
            (utc_text(time.taken_at_utc), time.time_source, time.confidence, content_hash),
        )
        conn.execute(
            load_sql("internal/update_photo_geo.sql"),
            (geo.lat, geo.lon, geo.camera_make, geo.camera_model, content_hash),
        )


@dataclass(frozen=True)
class ThumbStage:
    """A 256 px JPEG thumbnail, stored in the database without EXIF (ADR 0007).

    A sensitive photo (it has a document detection) is stored blurred, also on a re-run: the
    sharp thumbnail is never written for it (ADR 0015).
    """

    now: Callable[[], datetime]
    blur_radius: float
    name: str = STAGE_THUMB
    model_id: str = THUMB_MODEL_ID

    def compute(self, source: SourceFile) -> bytes:
        return make_thumbnail(source.data)

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: bytes) -> None:
        save_thumbnail(
            conn, content_hash, THUMB_SIZE, result, self.now(), blur_radius=self.blur_radius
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

    def _drop_stale(self, conn: sqlcipher3.Connection, content_hash: str) -> None:
        """Remove text, detections and text vector, and the document verdict built from them.

        The `docs` job waits for text, so it cannot drop its own detection: we do it here.
        """
        conn.execute(load_sql("internal/delete_id_detections.sql"), (content_hash,))
        conn.execute(load_sql("internal/delete_photo_text.sql"), (content_hash,))
        conn.execute(load_sql("internal/delete_vec_txt.sql"), (content_hash,))
        _drop_document(conn, content_hash, self.now())

    def save(
        self, conn: sqlcipher3.Connection, content_hash: str, result: MaskedText | None
    ) -> None:
        old = conn.execute(load_sql("internal/select_photo_text.sql"), (content_hash,)).fetchone()
        if result is None:
            if old is not None:  # a re-run found too little text: the old result is stale
                self._drop_stale(conn, content_hash)
            return
        # The text is new or changed, so its vector is made or rebuilt. Same transaction as the
        # text. Unchanged text keeps its vector: no job, so a re-run of OCR costs no embedding.
        if old is None or old[0] != result.text:
            requeue(conn, content_hash, STAGE_EMBED_TXT, EMBED_MODEL_ID, self.now())
            requeue(conn, content_hash, STAGE_DOCS, DOCS_MODEL_ID, self.now())  # input changed
        else:
            enqueue(conn, content_hash, STAGE_EMBED_TXT, EMBED_MODEL_ID, self.now())
            if _stored_detections(conn, content_hash) != _new_detections(result):
                # Same text, other detections (the masking code changed): the verdict is stale.
                requeue(conn, content_hash, STAGE_DOCS, DOCS_MODEL_ID, self.now())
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


def _stored_detections(conn: sqlcipher3.Connection, content_hash: str) -> set[tuple[str, str, str]]:
    rows = conn.execute(load_sql("internal/select_id_detections.sql"), (content_hash,))
    return {(str(r[0]), str(r[1]), str(r[2])) for r in rows.fetchall()}


def _new_detections(result: MaskedText) -> set[tuple[str, str, str]]:
    return {(d.kind, d.masked, d.hmac_hex) for d in result.detections}


def _drop_document(conn: sqlcipher3.Connection, content_hash: str, now: datetime) -> None:
    """The photo is not a document (any more): no link, no detection, a sharp thumbnail again."""
    unlink_photo(conn, content_hash)
    conn.execute(load_sql("internal/delete_doc_detection.sql"), (content_hash,))
    if restore_sharp_thumbnail(conn, content_hash):
        requeue(conn, content_hash, STAGE_THUMB, THUMB_MODEL_ID, now)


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
    hmac_key: Callable[[], bytes] | None = None  # read only when a tombstone exists

    def _forgotten(self, conn: sqlcipher3.Connection, content_hash: str) -> bool:
        if self.hmac_key is None or not has_tombstones(conn):
            return False
        return is_forgotten(conn, "faces", content_hash, self.hmac_key())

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
        if self._forgotten(conn, content_hash):
            return  # the owner forgot a person in this photo: its faces are not stored again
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


@dataclass(frozen=True)
class _DocInput:
    text: str  # masked OCR text
    prototype: bytes  # float32 vector of the prototype prompt


@dataclass(frozen=True)
class DocStage:
    """Is this photo an ID document? Which one? (spec 04; `classify_document`).

    It reads the stored masked text (`needs_text`: with no text or no image vector the job
    waits, unchanged), the stored `id_detections`, and the stored image vector. `compute` only
    embeds the prototype prompt (CPU, once per stage object). `save` classifies and writes
    `doc_detections` and, when the document has a number, links the photo to its `documents`
    entity. A document photo gets its stored thumbnail swapped for the blurred one; a photo that
    stops being one gets its thumb job requeued so the sharp thumbnail returns. A photo with no
    document signal gets no row: a re-run that finds no signal removes the old row and link. Same
    input, same output (idempotent).
    """

    embedder: Embedder
    prompt: str
    params: DocParams
    now: Callable[[], datetime]
    blur_radius: float
    name: str = STAGE_DOCS
    model_id: str = DOCS_MODEL_ID
    needs_text: bool = True
    input_sql: str = "internal/select_doc_input_text.sql"  # waits for text and image vector
    hmac_key: Callable[[], bytes] | None = None  # read only when a tombstone exists
    _prototype: list[bytes] = field(default_factory=list, compare=False, repr=False)

    def _forgotten(self, conn: sqlcipher3.Connection, doc_type: str, number_hmac: str) -> bool:
        if self.hmac_key is None or not has_tombstones(conn):
            return False
        return is_forgotten(conn, "document", f"{doc_type}|{number_hmac}", self.hmac_key())

    def compute(self, source: SourceFile) -> _DocInput:
        if not self._prototype:  # one short text per run, not one per photo
            self._prototype.append(bytes(self.embedder.embed_text([self.prompt])[0].tobytes()))
        return _DocInput(source.data.decode("utf-8"), self._prototype[0])

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: _DocInput) -> None:
        rows = conn.execute(load_sql("internal/select_id_detections.sql"), (content_hash,))
        detections = [IdDetection(r[0], r[1], r[2]) for r in rows.fetchall()]
        similarity = _image_similarity(conn, content_hash, result.prototype)
        found = classify_document(result.text, detections, similarity, params=self.params)
        if found.doc_type == "none":
            _drop_document(conn, content_hash, self.now())
            return
        unlink_photo(conn, content_hash)
        stamp = utc_text(self.now())
        conn.execute(
            load_sql("internal/upsert_doc_detection.sql"),
            (
                content_hash,
                found.doc_type,
                found.confidence,
                found.masked_number,
                found.number_hmac,
                json.dumps(list(found.signals)),
                stamp,
            ),
        )
        blur_stored_thumbnail(conn, content_hash, self.now(), blur_radius=self.blur_radius)
        if found.masked_number is not None and found.number_hmac is not None:
            if self._forgotten(conn, found.doc_type, found.number_hmac):
                return  # the owner forgot this card: the photo stays blurred, no entity returns
            link_photo(
                conn, content_hash, found.doc_type, found.masked_number, found.number_hmac, stamp
            )


def _image_similarity(
    conn: sqlcipher3.Connection, content_hash: str, prototype: bytes
) -> float | None:
    """Cosine of the stored image vector and the prototype. Both are unit length: a dot product."""
    row = conn.execute(load_sql("internal/select_vec_img.sql"), (content_hash,)).fetchone()
    if row is None:
        return None
    image = np.frombuffer(row[0], dtype=np.float32)
    text = np.frombuffer(prototype, dtype=np.float32)
    if image.shape != text.shape:
        return None
    return float(np.dot(image, text))


@dataclass(frozen=True)
class PlaceResult:
    """The POIs near a photo, best first, and the place chosen from them (None: no place)."""

    candidates: list[PlaceCandidate]
    choice: PlaceChoice | None


@dataclass(frozen=True)
class PlaceStage:
    """Where was this photo taken? POIs from the reference file, then one choice (ADR 0018).

    It reads the stored GPS, not the file (`needs_text`: the input is the text "lat,lon", or ""
    for a photo with no GPS). A photo with no GPS gets no place and no error. The coordinates
    live only inside `compute`: they are never logged, and only keys and names reach `save`.
    A `places` row is not made here: it needs 2 or more episodes,
    so `consolidate` makes it (`memory/places_rows.py`). Running again
    replaces the rows of the photo, so the result is the same (idempotent).
    """

    reference: ReferenceData
    settings: Settings
    config: PlaceScoringConfig = PlaceScoringConfig()
    name: str = STAGE_PLACES
    model_id: str = PLACES_MODEL_ID
    needs_text: bool = True
    input_sql: str = "internal/select_place_input.sql"

    def compute(self, source: SourceFile) -> PlaceResult:
        text = source.data.decode("utf-8")
        if not text:
            return PlaceResult([], None)
        lat, lon = (float(part) for part in text.split(","))
        candidates = lookup_places(
            GeoPoint(lat=lat, lon=lon), self.reference, settings=self.settings
        )
        scored = [
            ScoredInput(
                poi_id=c.poi_id,
                name=c.name,
                category=c.category,
                distance_m=c.distance_m,
                locality=c.locality,
            )
            for c in candidates
        ]
        choice = choose_place(scored, self.config)
        if choice is None and not candidates:
            # No POI in range: ADR 0018 still gives the photo its locality, if one is near.
            locality = lookup_locality(
                GeoPoint(lat=lat, lon=lon), self.reference, settings=self.settings
            )
            if locality is not None:
                choice = PlaceChoice(locality=locality.name, score=0.0)
        return PlaceResult(candidates, choice)

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: PlaceResult) -> None:
        conn.execute(load_sql("internal/delete_place_candidates.sql"), (content_hash,))
        conn.execute(load_sql("internal/delete_photo_place.sql"), (content_hash,))
        for rank, c in enumerate(result.candidates, start=1):
            score = score_candidate(c.distance_m, self.config.scale_m)
            conn.execute(
                load_sql("internal/insert_place_candidate.sql"),
                (content_hash, rank, c.source_id, c.name, c.category, c.distance_m, score),
            )
        choice = result.choice
        if choice is not None:
            # The sequential id is only a handle inside this run: store the stable OSM key.
            keys = {c.poi_id: c.source_id for c in result.candidates}
            poi_key = keys[choice.poi_id] if choice.poi_id is not None else None
            conn.execute(
                load_sql("internal/insert_photo_place.sql"),
                (content_hash, poi_key, choice.locality, choice.score),
            )
        # The owner's choice beats the derived one (ADR 0013): put it back after the rewrite.
        reapply_photo_place_conn(conn, content_hash, now=utc_text(datetime.now(UTC)))

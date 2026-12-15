"""Stages the worker can run: exif, thumb, embed_img, faces, places."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import sqlcipher3

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.db.tombstones import has_tombstones, is_forgotten
from pixelpal.ingest.jobs import (
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    FACES_MODEL_ID,
    PLACES_MODEL_ID,
    STAGE_EMBED_IMG,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_PLACES,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    requeue,
)
from pixelpal.ingest.workers import SourceFile
from pixelpal.memory.corrections import reapply_photo_place_conn
from pixelpal.memory.places_fuse import (
    PlaceChoice,
    PlaceScoringConfig,
    ScoredInput,
    choose_place,
    score_candidate,
)
from pixelpal.perception.embedder import Embedder
from pixelpal.perception.exif_tags import read_exif_tags
from pixelpal.perception.exif_time import ResolvedTime, resolve_time
from pixelpal.perception.faces import FaceDetector, FaceEmbedder, FaceParams, FoundFace, find_faces
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.geo_tags import GeoTags, read_geo_tags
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

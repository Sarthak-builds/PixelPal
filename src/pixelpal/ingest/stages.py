"""The stages the worker can run. Today: `exif`. Ticket 1.8 adds `thumb`."""

from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.ingest.jobs import EXIF_MODEL_ID, STAGE_EXIF
from pixelpal.ingest.workers import SourceFile
from pixelpal.perception.exif_tags import read_exif_tags
from pixelpal.perception.exif_time import ResolvedTime, resolve_time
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

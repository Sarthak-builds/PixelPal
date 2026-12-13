"""The sensitive tier (ADR 0015; spec 04, ticket 4.4).

A photo is sensitive when it has a `doc_detections` row. Its thumbnail is the blurred one and the
sharp thumbnail is not kept. These functions run inside a writer job: the caller owns the
transaction.
"""

from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.perception.thumbs import blur_thumbnail
from pixelpal.times import utc_text


def is_sensitive(conn: sqlcipher3.Connection, content_hash: str) -> bool:
    return (
        conn.execute(
            load_sql("internal/select_doc_detection_exists.sql"), (content_hash,)
        ).fetchone()
        is not None
    )


def save_thumbnail(
    conn: sqlcipher3.Connection,
    content_hash: str,
    size_px: int,
    jpeg: bytes,
    now: datetime,
    *,
    blur_radius: float,
) -> None:
    """Store a sharp thumbnail, blurred first when the photo is sensitive."""
    sensitive = is_sensitive(conn, content_hash)
    stored = blur_thumbnail(jpeg, blur_radius) if sensitive else jpeg
    conn.execute(
        load_sql("internal/upsert_thumbnail.sql"),
        (content_hash, size_px, stored, int(sensitive), utc_text(now)),
    )


def blur_stored_thumbnail(
    conn: sqlcipher3.Connection, content_hash: str, now: datetime, *, blur_radius: float
) -> None:
    """Swap a stored sharp thumbnail for its blurred copy. No thumbnail yet: nothing to do (the
    thumb stage blurs it when it runs). Already blurred: unchanged."""
    row = conn.execute(load_sql("internal/select_thumbnail.sql"), (content_hash,)).fetchone()
    if row is None or row[1]:
        return
    conn.execute(
        load_sql("internal/upsert_thumbnail.sql"),
        (content_hash, row[2], blur_thumbnail(bytes(row[0]), blur_radius), 1, utc_text(now)),
    )


def restore_sharp_thumbnail(conn: sqlcipher3.Connection, content_hash: str) -> bool:
    """Is the stored thumbnail a blurred one of a photo that is no longer a document?

    True means the caller must queue the thumb job so the sharp thumbnail returns. This module
    stays below `ingest/`: it does not queue jobs itself.
    """
    row = conn.execute(load_sql("internal/select_thumbnail.sql"), (content_hash,)).fetchone()
    return row is not None and bool(row[1])

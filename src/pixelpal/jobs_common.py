"""Job stage names, model ids and requeue: shared by `ingest/` and `memory/` (neutral module).

`memory/` must not import `ingest/`, so what both layers need lives here.
"""

from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text

STAGE_EXIF = "exif"
EXIF_MODEL_ID = "exif-v2"  # not a model: the version of our own EXIF code
STAGE_THUMB = "thumb"
THUMB_MODEL_ID = "thumb-v1"  # version of our own thumbnail code
STAGE_FACES = "faces"
FACES_MODEL_ID = "yunet2023mar-sface2021dec-v1"  # our face code and both models; bump to re-run
STAGE_OCR = "ocr"
OCR_MODEL_ID = "ocr-v1"  # version of our gate and masking code; bump it to re-run OCR
STAGE_DOCS = "docs"
DOCS_MODEL_ID = "docs-v1"  # version of our document rules and keyword lists; bump it to re-run
STAGE_PLACES = "places"
PLACES_MODEL_ID = "places-v1"  # version of our place lookup and scoring; bump it to re-run
STAGE_EMBED_IMG = "embed_img"
STAGE_EMBED_TXT = "embed_txt"
EMBED_MODEL_ID = "eg2-768-v1"  # version of our embedding code and prompts; bump it to re-embed


def requeue(
    conn: sqlcipher3.Connection, content_hash: str, stage: str, model_id: str, now: datetime
) -> None:
    """Make the job pending again, whatever its status: its input changed, the result is stale."""
    conn.execute(
        load_sql("internal/requeue_job.sql"), (content_hash, stage, model_id, utc_text(now))
    )

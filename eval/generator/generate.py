"""Seeded synthetic gallery, version 0: a timeline with noisy EXIF (ADR 0016).

No images and no models. Each photo is an injected L0 observation plus its exact truth.
The same seed always gives the same gallery.
"""

import hashlib
import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

START = datetime(2024, 1, 1, tzinfo=UTC)
SPAN_DAYS = 900
LOCAL = timezone(timedelta(hours=5, minutes=30))  # the persona lives in India
_OFFSET = "+05:30"


@dataclass(frozen=True)
class Photo:
    content_hash: str  # fake: sha256 of "seed:index"
    true_taken_at_utc: datetime  # the truth
    exif: dict[str, str]  # what the camera left behind: complete, partial, or empty
    filename: str


def generate(seed: int, count: int = 500) -> list[Photo]:
    rng = random.Random(seed)  # local generator: no global state
    photos = []
    for index in range(count):
        taken = START + timedelta(seconds=rng.randrange(SPAN_DAYS * 86_400))
        local = taken.astimezone(LOCAL)
        exif = {"DateTimeOriginal": local.strftime("%Y:%m:%d %H:%M:%S")}
        roll = rng.random()
        if roll < 0.7:
            exif["OffsetTimeOriginal"] = _OFFSET  # complete
        elif roll >= 0.85:
            exif = {}  # no EXIF at all (a screenshot, a forwarded picture)
        digest = hashlib.sha256(f"{seed}:{index}".encode()).hexdigest()
        photos.append(Photo(digest, taken, exif, f"IMG_{index:05d}.jpg"))
    return sorted(photos, key=lambda p: p.true_taken_at_utc)


def write_ground_truth(photos: list[Photo], path: Path) -> None:
    lines = [
        json.dumps(
            {
                "content_hash": p.content_hash,
                "true_taken_at_utc": p.true_taken_at_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "exif": p.exif,
                "filename": p.filename,
            }
        )
        for p in photos
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

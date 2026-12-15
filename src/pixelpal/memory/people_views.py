"""Read-only helpers for the People page: example faces per person (ids only, no pixels)."""

from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.people import list_people
from pixelpal.memory.review import ReviewItem

FaceRef = tuple[str, int]  # (content_hash, face_index)


def person_face_samples(
    conn: sqlcipher3.Connection, per_person: int = 6
) -> dict[int, list[FaceRef]]:
    """The best example faces of each person."""
    rows = conn.execute(load_sql("internal/select_person_face_samples.sql"), {"n": per_person})
    samples: dict[int, list[FaceRef]] = {}
    for person_id, content_hash, face_index in rows.fetchall():
        samples.setdefault(int(person_id), []).append((str(content_hash), int(face_index)))
    return samples


@dataclass(frozen=True)
class FaceGroup:
    """A labelled row of example faces on a review card."""

    label: str
    faces: tuple[FaceRef, ...]


def review_face_groups(conn: sqlcipher3.Connection, item: ReviewItem) -> list[FaceGroup]:
    """Faces that let a person judge a review card."""
    payload = item.payload
    samples = person_face_samples(conn)
    names = {
        p.id: p.display_name or f"Person {p.id}" for p in list_people(conn, include_hidden=True)
    }

    def group(person_id: int) -> FaceGroup:
        label = names.get(person_id, f"Person {person_id}")
        return FaceGroup(label, tuple(samples.get(person_id, [])))

    if item.kind == "merge":
        return [group(int(payload["person_a"])), group(int(payload["person_b"]))]
    if item.kind == "low_margin":
        this = (str(payload["content_hash"]), int(payload["face_index"]))
        return [FaceGroup("This face", (this,)), group(int(payload["person_id"]))]
    if item.kind == "self":
        return [group(int(payload["person_id"]))]
    return []


def person_photo_counts(conn: sqlcipher3.Connection) -> dict[int, int]:
    """Photos per person, for the People wall. A person with no faces left is not listed."""
    rows = conn.execute(load_sql("internal/select_person_photo_counts.sql")).fetchall()
    return {int(person_id): int(count) for person_id, count in rows}


def person_photos(
    conn: sqlcipher3.Connection, person_id: int, *, limit: int, offset: int = 0
) -> list[str]:
    """Content hashes of the photos a person appears in, newest first."""
    rows = conn.execute(
        load_sql("internal/select_person_photos.sql"),
        {"person_id": person_id, "limit": limit, "offset": offset},
    )
    return [str(row[0]) for row in rows.fetchall()]


def photo_page(conn: sqlcipher3.Connection, *, limit: int, offset: int = 0) -> list[str]:
    """One page of the whole library, newest first."""
    rows = conn.execute(
        load_sql("internal/select_photo_page.sql"), {"limit": limit, "offset": offset}
    )
    return [str(row[0]) for row in rows.fetchall()]

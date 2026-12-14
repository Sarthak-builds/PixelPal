"""Read-only helpers for the People page: example faces per person (ids only, no pixels)."""

from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.people import list_people
from pixelpal.memory.review import ReviewItem
from pixelpal.memory.sensitive import is_sensitive

FaceRef = tuple[str, int]  # (content_hash, face_index)


def person_face_samples(
    conn: sqlcipher3.Connection, per_person: int = 6
) -> dict[int, list[FaceRef]]:
    """The best example faces of each person. Faces from document photos are never listed."""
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
    """Faces that let a person judge a review card. Document photos are never shown."""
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
        shown = () if is_sensitive(conn, this[0]) else (this,)
        return [FaceGroup("This face", shown), group(int(payload["person_id"]))]
    if item.kind == "self":
        return [group(int(payload["person_id"]))]
    return []

"""Arm A0: metadata SQL only. No pipeline, no model, no embedder (ADR 0016, spec 09, ticket 9.5).

A0 is a weak baseline on purpose. It answers only photo sets: the photos that hold every person
and every place whose name the question contains. It has no time parser, no episodes, and no
text search, so every other question kind gets an empty, non-abstained answer.
`ArmAnswer` lives here because A0 is the simplest arm and `eval/arms.py` imports this module.
"""

from dataclasses import dataclass

import sqlcipher3

from eval.world_db import person_id_for_name

_PERSON_NAMES = "select display_name from persons where display_name is not null"
_PERSON_PHOTOS = (
    "select distinct f.content_hash from face_assignments f"
    " join persons p on p.id = f.person_id where p.display_name = ?"
)
_PLACE_NAMES = "select name, poi_key from places where kind = 'poi'"
_PLACE_PHOTOS = "select content_hash from photo_places where poi_key = ?"


@dataclass(frozen=True)
class ArmAnswer:
    photo_ids: tuple[str, ...]
    person_ids: tuple[str, ...]
    poi_ids: tuple[str, ...]
    count: int
    datetime_iso: str | None
    text: str
    abstained: bool


def _named(conn: sqlcipher3.Connection, question: str) -> tuple[list[str], list[str]]:
    """Person names and place POI keys whose name appears in the question (case-insensitive)."""
    text = question.lower()
    people = [name for (name,) in conn.execute(_PERSON_NAMES) if name.lower() in text]
    places = [key for name, key in conn.execute(_PLACE_NAMES) if name.lower() in text]
    return people, places


def _photos_matching(conn: sqlcipher3.Connection, people: list[str], places: list[str]) -> set[str]:
    """Photos with every named person and every named place (an intersection)."""
    sets = [{h for (h,) in conn.execute(_PERSON_PHOTOS, (name,))} for name in people]
    sets += [{h for (h,) in conn.execute(_PLACE_PHOTOS, (key,))} for key in places]
    return set.intersection(*sets) if sets else set()


def answer_a0(conn: sqlcipher3.Connection, question: str) -> ArmAnswer:
    people, places = _named(conn, question)
    photo_ids = tuple(sorted(_photos_matching(conn, people, places)))
    person_ids = tuple(pid for pid in map(person_id_for_name, people) if pid is not None)
    poi_ids = tuple(places)  # the POI key is the world POI id (see world_db._insert_places)
    return ArmAnswer(
        photo_ids=photo_ids,
        person_ids=person_ids,
        poi_ids=poi_ids,
        count=len(photo_ids),
        datetime_iso=None,
        text="",
        abstained=False,
    )

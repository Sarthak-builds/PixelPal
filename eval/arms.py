"""Arms A0 to A5 for the scaled eval (ADR 0016, spec 09, ticket 9.5).

Each arm adds one layer on top of the one before. A0 is metadata SQL only (`baseline_a0`). A1
to A5 run the real query pipeline with an arm switch: the RRF weights (fts, img, txt), the
person and place filters, and the episode intents. The DB of each arm holds only the layers the
arm uses (`Populate`). No retrieval logic is copied here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import sqlcipher3

from eval.baseline_a0 import ArmAnswer, answer_a0
from eval.world_db import Populate, person_id_for_name, poi_id_for_name
from pixelpal.config import Settings
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.pipeline import AskOutcome, PipelineDeps, ask
from pixelpal.query.types import ArmSwitches

IST = ZoneInfo("Asia/Kolkata")
KEY = b"k" * 32  # the query log needs a key; arm runs use a fixed synthetic one, never a real key


@dataclass(frozen=True)
class ArmConfig:
    name: str
    populate: Populate
    rrf_weights: tuple[float, float, float]  # (fts, img, txt)
    person_place_filters: bool
    episode_intents: bool


ARMS: dict[str, ArmConfig] = {
    "A0": ArmConfig("A0", Populate(faces=True, places=True), (1.0, 1.0, 1.0), False, False),
    "A1": ArmConfig("A1", Populate(), (0.0, 1.0, 0.0), False, False),
    "A2": ArmConfig("A2", Populate(ocr=True), (1.0, 1.0, 1.0), False, False),
    "A3": ArmConfig(
        "A3", Populate(ocr=True, faces=True, places=True), (1.0, 1.0, 1.0), True, False
    ),
    "A4": ArmConfig(
        "A4",
        Populate(ocr=True, faces=True, places=True, episodes=True),
        (1.0, 1.0, 1.0),
        True,
        True,
    ),
    "A5": ArmConfig(
        "A5",
        Populate(ocr=True, faces=True, places=True, episodes=True, facts=True),
        (1.0, 1.0, 1.0),
        True,
        True,
    ),
}


def settings_for_arm(arm: ArmConfig) -> Settings:
    return Settings(search_rrf_weights=list(arm.rrf_weights))


def run_question(
    conn: sqlcipher3.Connection, arm: ArmConfig, question: str, *, now: datetime
) -> ArmAnswer:
    if arm.name == "A0":
        return answer_a0(conn, question)
    deps = PipelineDeps(
        embedder=FakeEmbedder(),
        settings=settings_for_arm(arm),
        hmac_key=KEY,
        home_tz=IST,
        arm=ArmSwitches(arm.person_place_filters, arm.episode_intents),
    )
    return _to_answer(ask(conn, deps, question, now=now, new=True))


def _ids_from_rows(
    rows: list[dict[str, Any]], key: str, lookup: Callable[[str], str | None]
) -> tuple[str, ...]:
    """Map the display names in one column of the rows back to world ids (names are data)."""
    found: list[str] = []
    for row in rows:
        name = row.get(key)
        if not name:
            continue
        world_id = lookup(str(name))
        if world_id is not None and world_id not in found:
            found.append(world_id)
    return tuple(found)


def _named(rows: list[dict[str, Any]], kind: str, column: str) -> list[dict[str, Any]]:
    """Rows as `{column: name}`. `about_entity` rows carry the name in `label`, tagged by kind."""
    named: list[dict[str, Any]] = []
    for row in rows:
        if column in row:
            named.append({column: row[column]})
        elif row.get("kind") == kind and row.get("label"):
            named.append({column: row["label"]})
    return named


def _to_answer(outcome: AskOutcome) -> ArmAnswer:
    rows = outcome.plan.rows
    photo_ids = tuple(outcome.answer.photo_ids)
    count = int(rows[0]["count"]) if rows and "count" in rows[0] else len(photo_ids)
    start = rows[0].get("start_utc") if rows else None
    return ArmAnswer(
        photo_ids=photo_ids,
        person_ids=_ids_from_rows(_named(rows, "person", "name"), "name", person_id_for_name),
        poi_ids=_ids_from_rows(_named(rows, "place", "place_name"), "place_name", poi_id_for_name),
        count=count,
        datetime_iso=str(start) if start is not None else None,
        text=outcome.answer.text,
        abstained=not photo_ids and not rows,
    )

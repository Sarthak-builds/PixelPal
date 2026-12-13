"""Arms A0 to A5 on a small synthetic world (ADR 0016, spec 09, ticket 9.5). No model, no data."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import sqlcipher3
from eval.arms import ARMS, run_question
from eval.baseline_a0 import answer_a0
from eval.generator.questions import person_name, poi_name
from eval.generator.world import World, generate_world
from eval.world_db import Populate, build_world_db

from pixelpal.config import Settings
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.pipeline import PipelineDeps, ask
from pixelpal.query.types import ArmSwitches

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=IST)
KEY = b"k" * 32
ASHA = "p_00"  # person_name("p_00") is "Asha"


@pytest.fixture(scope="module")
def world() -> World:
    return generate_world(1, photos=120, personas=4)


def _photos_with(world: World, persona: str) -> set[str]:
    return {p.content_id for p in world.photos if persona in p.person_ids}


def _deps(arm: ArmSwitches | None) -> PipelineDeps:
    return PipelineDeps(FakeEmbedder(), Settings(), KEY, IST, arm=arm)


def test_a0_uses_metadata_sql_only(world: World) -> None:
    conn = build_world_db(world, populate=ARMS["A0"].populate)

    answer = answer_a0(conn, f"who was with {person_name(ASHA)}")

    assert set(answer.photo_ids) == _photos_with(world, ASHA)
    assert answer.person_ids == (ASHA,)


def test_a1_uses_image_vectors_only() -> None:
    arm = ARMS["A1"]

    assert arm.rrf_weights == (0.0, 1.0, 0.0)
    assert arm.populate == Populate()
    assert not arm.person_place_filters
    assert not arm.episode_intents


def test_a2_adds_ocr_and_fts() -> None:
    arm = ARMS["A2"]

    assert arm.rrf_weights == (1.0, 1.0, 1.0)
    assert arm.populate == Populate(ocr=True)
    assert not arm.person_place_filters


def test_a3_adds_person_filters(world: World) -> None:
    arm = ARMS["A3"]
    conn: sqlcipher3.Connection = build_world_db(world, populate=arm.populate)

    answer = run_question(conn, arm, f"who was with {person_name(ASHA)}", now=NOW)

    assert arm.populate == Populate(faces=True, places=True, ocr=True)
    assert answer.photo_ids
    assert set(answer.photo_ids) <= _photos_with(world, ASHA)


def test_a4_adds_episode_runners(world: World) -> None:
    arm = ARMS["A4"]
    conn = build_world_db(world, populate=arm.populate)

    answer = run_question(conn, arm, f"who was with {person_name(ASHA)}", now=NOW)

    assert arm.episode_intents
    assert arm.populate.episodes
    assert not arm.populate.facts
    assert not answer.abstained
    assert answer.person_ids


def test_a5_runs_full_pipeline(world: World) -> None:
    arm = ARMS["A5"]
    conn = build_world_db(world, populate=arm.populate)

    answer = run_question(conn, arm, f"who was with {person_name(ASHA)}", now=NOW)

    assert arm.populate == Populate(True, True, True, True, True)
    assert arm.episode_intents
    assert not answer.abstained


def test_default_pipeline_unchanged_when_arm_is_none(world: World) -> None:
    conn = build_world_db(world, populate=ARMS["A5"].populate)
    query = f"who was with {person_name(ASHA)}"

    base = ask(conn, _deps(None), query, now=NOW, new=True)
    switched = ask(conn, _deps(ArmSwitches()), query, now=NOW, new=True)

    assert base.plan.photo_ids == switched.plan.photo_ids
    assert base.answer.text == switched.answer.text


def test_world_db_has_named_persons_and_places(world: World) -> None:
    conn = build_world_db(world, populate=Populate(faces=True, places=True))

    persons = {row[0] for row in conn.execute("select display_name from persons")}
    places = {row[0] for row in conn.execute("select name from places")}

    assert persons == {person_name(pid) for pid in world.personas}
    assert places == {poi_name(p.poi_id) for p in world.photos if p.poi_id is not None}


def test_about_entity_rows_map_to_person_and_poi_ids_when_tagged_by_kind() -> None:
    from eval.arms import _named
    from eval.world_db import person_id_for_name, poi_id_for_name

    rows = [
        {"kind": "person", "label": "Asha"},
        {"kind": "place", "label": "Bean Cafe"},
        {"kind": "episode", "label": "episode 2025-01-01"},
    ]
    assert [person_id_for_name(r["name"]) for r in _named(rows, "person", "name")] == ["p_00"]
    assert [poi_id_for_name(r["place_name"]) for r in _named(rows, "place", "place_name")] == [
        "poi_0"
    ]

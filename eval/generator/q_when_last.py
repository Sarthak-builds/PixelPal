"""Category `when_last`: "when did I last see X" (ADR 0016, spec 09, ticket 9.4).

The gold comes from the world's ground truth (`last_seen` and the episodes), never from the
system under test. Phrasing copies the golden last_seen_person queries so the parser reads it.
"""

from collections.abc import Sequence
from datetime import datetime

from eval.generator.questions import EVAL_SEEDS, Question, person_name, poi_name
from eval.generator.world import World, WorldEpisode

CATEGORY = "when_last"


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    questions: list[Question] = []
    for world, seed in zip(worlds, seeds, strict=True):
        questions.extend(_world_questions(world, seed))
    return questions


def _world_questions(world: World, seed: int) -> list[Question]:
    episodes = {e.episode_id: e for e in world.episodes}
    rows: list[tuple[str, str, datetime]] = []  # (text, persona, gold)
    for person in world.personas:
        text = f"when did I last see {person_name(person)}"
        rows.append((text, person, world.last_seen[person]))
    for (person, poi), episode_ids in world.visits.items():
        text = f"when did I last see {person_name(person)} at {poi_name(poi)}"
        rows.append((text, person, _latest_end(episodes, episode_ids)))
    return [
        Question(
            question_id=f"{CATEGORY}-{seed}-{index}",
            category=CATEGORY,
            text=text,
            gold_kind="datetime",
            gold=(gold.isoformat(),),
            world_seed=seed,
            persona=person,
            month=None,
        )
        for index, (text, person, gold) in enumerate(rows)
    ]


def _latest_end(episodes: dict[str, WorldEpisode], episode_ids: tuple[str, ...]) -> datetime:
    return max(episodes[episode_id].end_utc for episode_id in episode_ids)

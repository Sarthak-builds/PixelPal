"""who_with question generator (ticket 9.4, ADR 0016).

Gold is the set of persons who were at a POI in a month, taken from the world's episodes and
never from the system under test. Each phrasing uses the same gold. The phrasings are the forms
the who_with rule in src/pixelpal/query/intent.py accepts, and months are absolute so the
parser never depends on a `now`.
"""

from collections.abc import Sequence
from itertools import product

from eval.generator.questions import EVAL_SEEDS, Question, poi_name
from eval.generator.world import World

_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_PHRASINGS = (
    "who was with me at {poi} in {when}",
    "who was I with at {poi} in {when}",
    "with whom did I go to {poi} in {when}",
)


def make_questions(
    worlds: Sequence[World],
    seeds: Sequence[int] = EVAL_SEEDS,
) -> list[Question]:
    return [
        question
        for world, seed in zip(worlds, seeds, strict=True)
        for question in _world_questions(world, seed)
    ]


def _world_questions(world: World, seed: int) -> list[Question]:
    gold = _gold_by_combo(world)
    return [
        _question(seed, index, phrasing, poi_id, month, people)
        for index, (phrasing, ((poi_id, month), people)) in enumerate(
            product(_PHRASINGS, sorted(gold.items()))
        )
    ]


def _gold_by_combo(world: World) -> dict[tuple[str, str], tuple[str, ...]]:
    """Map (poi_id, month) to the sorted persons there. Empty sets are dropped (no gold)."""
    people: dict[tuple[str, str], set[str]] = {}
    for episode in world.episodes:
        people.setdefault((episode.poi_id, episode.month), set()).update(episode.person_ids)
    return {key: tuple(sorted(ids)) for key, ids in people.items() if ids}


def _question(
    seed: int,
    index: int,
    phrasing: str,
    poi_id: str,
    month: str,
    people: tuple[str, ...],
) -> Question:
    return Question(
        question_id=f"who_with-{seed}-{index}",
        category="who_with",
        text=phrasing.format(poi=poi_name(poi_id), when=_month_text(month)),
        gold_kind="person_set",
        gold=people,
        world_seed=seed,
        persona=None,
        month=month,
    )


def _month_text(month: str) -> str:
    """Turn "YYYY-MM" into "March 2025", the form the golden queries use."""
    year, number = month.split("-")
    return f"{_MONTH_NAMES[int(number) - 1]} {year}"

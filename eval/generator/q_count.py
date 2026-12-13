"""Count questions for the phase 09 eval (ADR 0016, spec 09, ticket 9.4).

Templates follow the golden `count_events` phrasing in tests/golden/queries.py. Gold counts
come from the world's episodes, never from the system under test. Zero answers are sampled
with a fixed seed and capped at 15% of the set, so they cannot dominate the score.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass

from eval.generator.questions import EVAL_SEEDS, Question, person_name, poi_name
from eval.generator.world import World

_MONTHS = (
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
_MAX_ZERO_SHARE = 0.15
_ZERO_SAMPLE_SEED = 94  # fixed, so the zero sample is the same on every run


@dataclass(frozen=True)
class _Candidate:
    world_seed: int
    text: str
    gold: int
    persona: str | None
    month: str  # "YYYY-MM"


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    if len(worlds) != len(seeds):
        raise ValueError("need one world per seed")
    positives: list[_Candidate] = []
    zeros: list[_Candidate] = []
    for seed, world in zip(seeds, worlds, strict=True):
        for candidate in _candidates(seed, world):
            (positives if candidate.gold > 0 else zeros).append(candidate)
    return _to_questions(positives + _sample_zeros(positives, zeros))


def _candidates(seed: int, world: World) -> list[_Candidate]:
    months = _month_range(world)
    found: list[_Candidate] = []
    for poi in sorted(world.pois, key=lambda p: p.poi_id):
        found.extend(_poi_month_candidates(seed, world, poi.poi_id, months))
        found.extend(_poi_year_candidates(seed, world, poi.poi_id, months))
    for persona in sorted(world.personas):
        found.extend(_persona_month_candidates(seed, world, persona, months))
    return found


def _poi_month_candidates(
    seed: int, world: World, poi_id: str, months: list[str]
) -> list[_Candidate]:
    name = poi_name(poi_id)
    return [
        _Candidate(
            seed,
            f"how many times did I go to {name} in {_label(month)}",
            _count(world, month, poi_id=poi_id),
            None,
            month,
        )
        for month in months
    ]


def _poi_year_candidates(
    seed: int, world: World, poi_id: str, months: list[str]
) -> list[_Candidate]:
    name = poi_name(poi_id)
    return [
        _Candidate(
            seed,
            f"how many times did I go to {name} in {year}",
            _count(world, year, poi_id=poi_id),
            None,
            _first_month(world, year, poi_id),
        )
        for year in sorted({month[:4] for month in months})
    ]


def _persona_month_candidates(
    seed: int, world: World, persona: str, months: list[str]
) -> list[_Candidate]:
    name = person_name(persona)
    return [
        _Candidate(
            seed,
            f"how many times did I meet {name} in {_label(month)}",
            _count(world, month, persona=persona),
            persona,
            month,
        )
        for month in months
    ]


def _count(world: World, prefix: str, poi_id: str | None = None, persona: str | None = None) -> int:
    """Episodes whose UTC month starts with `prefix` ("YYYY-MM" or "YYYY")."""
    return sum(
        1
        for e in world.episodes
        if e.month.startswith(prefix)
        and (poi_id is None or e.poi_id == poi_id)
        and (persona is None or persona in e.person_ids)
    )


def _first_month(world: World, year: str, poi_id: str) -> str:
    """The first month of the year with an episode at the place; January when there is none."""
    months = [e.month for e in world.episodes if e.month.startswith(year) and e.poi_id == poi_id]
    return min(months, default=f"{year}-01")


def _month_range(world: World) -> list[str]:
    """Every calendar month from the world's first episode to its last, so zeros are real."""
    first = min(e.month for e in world.episodes)
    last = max(e.month for e in world.episodes)
    year, month = int(first[:4]), int(first[5:])
    end = (int(last[:4]), int(last[5:]))
    months: list[str] = []
    while (year, month) <= end:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def _label(month: str) -> str:
    return f"{_MONTHS[int(month[5:]) - 1]} {month[:4]}"


def _sample_zeros(positives: list[_Candidate], zeros: list[_Candidate]) -> list[_Candidate]:
    """Keep zeros at or below 15% of the set: z <= 0.15 * p / 0.85."""
    allowed = int(_MAX_ZERO_SHARE * len(positives) / (1 - _MAX_ZERO_SHARE))
    rng = random.Random(_ZERO_SAMPLE_SEED)
    return rng.sample(zeros, min(allowed, len(zeros)))


def _to_questions(candidates: list[_Candidate]) -> list[Question]:
    questions: list[Question] = []
    counters: dict[int, int] = {}
    for candidate in sorted(candidates, key=lambda c: (c.world_seed, c.text)):
        index = counters.get(candidate.world_seed, 0)
        counters[candidate.world_seed] = index + 1
        questions.append(
            Question(
                question_id=f"count-{candidate.world_seed}-{index:04d}",
                category="count",
                text=candidate.text,
                gold_kind="count",
                gold=(str(candidate.gold),),
                world_seed=candidate.world_seed,
                persona=candidate.persona,
                month=candidate.month,
            )
        )
    return questions

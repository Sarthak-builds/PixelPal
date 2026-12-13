"""Abstention questions: they ask for things the world does not hold (ADR 0016, ticket 9.4).

The right answer is no answer, so every gold is `none` with an empty tuple. Names, place and
document types are invented here and checked against the world in the tests. Months are
2030 to 2031, outside the photo range of the world (2025 to 2026), so a system that invents
a match from a nearby month fails.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from eval.generator.questions import EVAL_SEEDS, Question, poi_name
from eval.generator.world import World

CATEGORY = "abstention"
UNKNOWN_PERSONS = (
    "Zorro",
    "Moon Dog",
    "Captain Nemo",
    "Gandalf",
    "Lara Zed",
    "Ziggy",
    "Rex",
    "Brock",
)
UNKNOWN_POIS = (
    "Moon Base",
    "Dragon Lair",
    "Sky Tower",
    "Pirate Cove",
    "Mars Diner",
    "Ice Palace",
    "Ghost Farm",
    "Lava Gym",
)
ABSENT_DOC_TYPES = ("voter id", "ration card", "driving licence", "birth certificate")
PER_TEMPLATE_PER_WORLD = 8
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
_OUT_OF_RANGE_MONTHS = 24  # 2030-01 to 2031-12, all after the world's photo dates


@dataclass(frozen=True)
class _Slots:
    person: str
    place: str
    doc: str
    poi: str  # an existing place name, so only the month is unknown
    month: str  # "March 2030"
    day: str  # "14 March 2030"


def _when_last(s: _Slots) -> str:
    return f"when did I last see {s.person}"


def _count_visits(s: _Slots) -> str:
    return f"how many times did I go to {s.place} in {s.month}"


def _show_doc(s: _Slots) -> str:
    return f"show my {s.doc} from {s.month}"


def _who_with(s: _Slots) -> str:
    return f"who was I with at {s.poi} in {s.month}"


def _where_on(s: _Slots) -> str:
    return f"where was I on {s.day}"


_TEMPLATES: tuple[Callable[[_Slots], str], ...] = (
    _when_last,
    _count_visits,
    _show_doc,
    _who_with,
    _where_on,
)


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    questions: list[Question] = []
    for seed, world in zip(seeds, worlds, strict=True):
        questions.extend(_world_questions(world, seed))
    return questions


def _world_questions(world: World, seed: int) -> list[Question]:
    questions: list[Question] = []
    for slot, template in enumerate(_TEMPLATES):
        for i in range(PER_TEMPLATE_PER_WORLD):
            n = slot * PER_TEMPLATE_PER_WORLD + i
            month_key = _out_of_range_key(n)
            slots = _slots(world, n, month_key)
            questions.append(
                Question(
                    question_id=f"{CATEGORY}-{seed}-{n:03d}",
                    category=CATEGORY,
                    text=template(slots),
                    gold_kind="none",
                    gold=(),
                    world_seed=seed,
                    persona=None,
                    month=month_key,
                )
            )
    return questions


def _slots(world: World, n: int, month_key: str) -> _Slots:
    year, month = int(month_key[:4]), int(month_key[5:])
    month_text = f"{_MONTH_NAMES[month - 1]} {year}"
    poi_id = world.pois[n % len(world.pois)].poi_id
    return _Slots(
        person=UNKNOWN_PERSONS[n % len(UNKNOWN_PERSONS)],
        place=UNKNOWN_POIS[n % len(UNKNOWN_POIS)],
        doc=ABSENT_DOC_TYPES[n % len(ABSENT_DOC_TYPES)],
        poi=poi_name(poi_id),
        month=month_text,
        day=f"{1 + n % 28} {month_text}",
    )


def _out_of_range_key(n: int) -> str:
    index = n % _OUT_OF_RANGE_MONTHS
    return f"{2030 + index // 12}-{index % 12 + 1:02d}"

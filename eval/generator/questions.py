"""Question model, split rule, and category registry for the phase 09 eval (ADR 0016).

Each category lives in its own module `eval/generator/q_<category>.py` with
`make_questions(worlds: Sequence[World]) -> list[Question]`. A question holds the text a user
would type and the gold answer taken from the world's ground truth, never from the system.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from eval.generator.world import World, generate_world

CATEGORIES = (
    "who_with",
    "when_last",
    "document_fetch",
    "count",
    "temporal_order",
    "knowledge_update",
    "abstention",
    "about_entity",
)
EVAL_SEEDS = (1, 2, 3)
EVAL_PERSONAS = 8
MIN_PER_CATEGORY = 100

GoldKind = Literal[
    "photo_set", "person_set", "poi_set", "count", "datetime", "ordered_ids", "text", "none"
]


@dataclass(frozen=True)
class Question:
    question_id: str  # "<category>-<seed>-<index>"
    category: str
    text: str  # what the user types
    gold_kind: GoldKind
    gold: tuple[str, ...]  # ids, a number as text, an ISO datetime, or () for "no answer"
    world_seed: int
    persona: str | None  # split key when set
    month: str | None  # "YYYY-MM"; split key when persona is None


def eval_worlds() -> list[World]:
    return [generate_world(seed, photos=500, personas=EVAL_PERSONAS) for seed in EVAL_SEEDS]


def split_key(question: Question) -> str:
    """Questions about the same persona (or, with no persona, the same month) never separate."""
    if question.persona is not None:
        return f"persona:{question.persona}"
    return f"month:{question.month}"


def split_questions(
    questions: Sequence[Question],
) -> tuple[list[Question], list[Question]]:
    """Dev and test by key, never at random. Keys are sorted; every third key goes to test."""
    keys = sorted({split_key(q) for q in questions})
    test_keys = {k for i, k in enumerate(keys) if i % 3 == 2}
    dev = [q for q in questions if split_key(q) not in test_keys]
    test = [q for q in questions if split_key(q) in test_keys]
    return dev, test


_PERSON_NAMES = ("Asha", "Ravi", "Meera", "Kiran", "Dev", "Isha", "Neel", "Tara")
_POI_NAMES = (
    "Bean Cafe",
    "Lake Park",
    "Iron Gym",
    "Corner Market",
    "Central Station",
    "Book Cafe",
    "Hill Temple",
    "Sea Mall",
)


def person_name(person_id: str) -> str:
    """Display name for a world persona id such as `p_03`. The DB loader uses the same name."""
    return _PERSON_NAMES[int(person_id.removeprefix("p_")) % len(_PERSON_NAMES)]


def poi_name(poi_id: str) -> str:
    """Place name for a world POI id such as `poi_2`. The DB loader uses the same name."""
    return _POI_NAMES[int(poi_id.removeprefix("poi_")) % len(_POI_NAMES)]


def all_questions(
    worlds: Sequence[World] | None = None, seeds: Sequence[int] = EVAL_SEEDS
) -> list[Question]:
    """Every category over the eval worlds (or the given worlds, paired with `seeds`)."""
    import importlib

    chosen = list(worlds) if worlds is not None else eval_worlds()
    questions: list[Question] = []
    for category in CATEGORIES:
        module = importlib.import_module(f"eval.generator.q_{category}")
        questions.extend(module.make_questions(chosen, seeds))
    return questions

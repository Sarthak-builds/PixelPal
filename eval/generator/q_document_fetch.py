"""Category document_fetch: "show my <doc type> from <month>" (ADR 0016, spec 09, ticket 9.4).

The gold is the set of world photos of that document type. The phrasing follows the golden
`find_document` queries (tests/golden/queries.py) so the intent rules and slot gazetteer read it.
Months are UTC, as the world stores them. Extra phrasings are added only when the combinations
do not reach MIN_PER_CATEGORY.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from eval.generator.questions import EVAL_SEEDS, MIN_PER_CATEGORY, Question
from eval.generator.world import World, WorldPhoto

CATEGORY = "document_fetch"
_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
_BASE_MONTHLY = "show my {doc} from {month}"
_PLAIN = "show my {doc}"
_VARIANTS = ("find my {doc} card from {month}", "where is my {doc} from {month}")


@dataclass(frozen=True)
class _Spec:
    seed: int
    doc_type: str
    month: str  # "YYYY-MM"; for a plain question, the month of the earliest matching photo
    gold: tuple[str, ...]
    monthly: bool


def _month_key(photo: WorldPhoto) -> str:
    return f"{photo.taken_at_utc:%Y-%m}"


def _gold(photos: Sequence[WorldPhoto], month: str | None) -> tuple[str, ...]:
    return tuple(sorted(p.content_id for p in photos if month is None or _month_key(p) == month))


def _world_specs(world: World, seed: int) -> list[_Spec]:
    doc_types = sorted({p.doc_type for p in world.photos if p.doc_type is not None})
    specs: list[_Spec] = []
    for doc_type in doc_types:
        matching = [p for p in world.photos if p.doc_type == doc_type]
        for month in sorted({_month_key(p) for p in matching}):
            gold = _gold(matching, month)
            specs.append(_Spec(seed, doc_type, month, gold, monthly=True))
        earliest = min(matching, key=lambda p: p.taken_at_utc)
        gold = _gold(matching, None)
        specs.append(_Spec(seed, doc_type, _month_key(earliest), gold, monthly=False))
    return specs


def _month_words(month: str) -> str:
    return f"{_MONTH_NAMES[int(month[5:]) - 1]} {month[:4]}"


def _render(spec: _Spec, template: str) -> str:
    return template.format(doc=spec.doc_type, month=_month_words(spec.month))


def _number(pairs: list[tuple[_Spec, str]]) -> list[Question]:
    next_index: dict[int, int] = {}
    questions: list[Question] = []
    for spec, text in pairs:
        index = next_index.get(spec.seed, 0)
        next_index[spec.seed] = index + 1
        questions.append(
            Question(
                question_id=f"{CATEGORY}-{spec.seed}-{index}",
                category=CATEGORY,
                text=text,
                gold_kind="photo_set",
                gold=spec.gold,
                world_seed=spec.seed,
                persona=None,
                month=spec.month,
            )
        )
    return questions


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    specs = [
        spec
        for seed, world in zip(seeds, worlds, strict=True)
        for spec in _world_specs(world, seed)
    ]
    pairs = [(spec, _render(spec, _BASE_MONTHLY if spec.monthly else _PLAIN)) for spec in specs]
    for template in _VARIANTS:
        if len(pairs) >= MIN_PER_CATEGORY:
            break
        pairs.extend((spec, _render(spec, template)) for spec in specs if spec.monthly)
    return _number(pairs)

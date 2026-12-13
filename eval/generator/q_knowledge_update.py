"""knowledge_update questions (spec 09, ticket 9.4, ADR 0016).

A persona's gym changes once (`World.updates`). Questions ask where they go now, where they
went before the change, and where they went in months around it. The gold answer comes from
the world's ground truth only: a month that ends before the change gives the old place, any
other month gives the new one.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from eval.generator.questions import EVAL_SEEDS, Question, person_name
from eval.generator.world import FactUpdate, World

CATEGORY = "knowledge_update"
PREDICATE = "gym_poi"
WINDOW_MONTHS = 4  # months asked on each side of the change


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    found: list[Question] = []
    for seed, world in zip(seeds, worlds, strict=True):
        found.extend(_questions_for_world(seed, world))
    return found


def _questions_for_world(seed: int, world: World) -> list[Question]:
    first, last = (
        _month_index(world.photos[0].taken_at_utc),
        _month_index(world.photos[-1].taken_at_utc),
    )
    found: list[Question] = []
    for update in world.updates:
        if update.predicate != PREDICATE:
            continue
        for text, gold, month in _specs(update, first, last):
            number = len(found) + 1
            found.append(
                Question(
                    question_id=f"{CATEGORY}-{seed}-{number}",
                    category=CATEGORY,
                    text=text,
                    gold_kind="text",
                    gold=(gold,),
                    world_seed=seed,
                    persona=update.person_id,
                    month=month,
                )
            )
    return found


def _specs(update: FactUpdate, first: int, last: int) -> list[tuple[str, str, str]]:
    """Return (text, gold, "YYYY-MM") for every question about one update."""
    name = person_name(update.person_id)
    change_index = _month_index(update.changed_on_utc)
    change_label = _label(change_index)
    specs = [
        (f"where does {name} go to the gym now", update.new_value, _key(change_index)),
        (
            f"where did {name} go to the gym before {change_label}",
            update.old_value,
            _key(change_index),
        ),
    ]
    for offset in _window_offsets():
        index = change_index + offset
        if not first <= index <= last:
            continue
        text = f"where did {name} go to the gym in {_label(index)}"
        specs.append((text, _gold_in_month(update, index), _key(index)))
    return specs


def _window_offsets() -> list[int]:
    before = [-k for k in range(WINDOW_MONTHS, 0, -1)]
    after = list(range(1, WINDOW_MONTHS + 1))
    return before + after


def _gold_in_month(update: FactUpdate, index: int) -> str:
    """A month that ends before the change still has the old place; later months have the new."""
    month_end = _month_start(index + 1)
    return update.old_value if month_end <= update.changed_on_utc else update.new_value


def _month_index(moment: datetime) -> int:
    return moment.year * 12 + (moment.month - 1)


def _month_start(index: int) -> datetime:
    year, month = divmod(index, 12)
    return datetime(year, month + 1, 1, tzinfo=UTC)


def _label(index: int) -> str:
    return _month_start(index).strftime("%B %Y")


def _key(index: int) -> str:
    return _month_start(index).strftime("%Y-%m")

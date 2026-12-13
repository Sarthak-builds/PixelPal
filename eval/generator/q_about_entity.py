"""about_entity category (ADR 0012): what the graph knows about one place or one person.

Gold comes from the world's visits (person, poi) pairs, which the world builds from its episodes.
The phrasing matches the golden about_entity queries in tests/golden/queries/.
"""

from collections.abc import Sequence
from dataclasses import replace

from eval.generator.questions import EVAL_SEEDS, Question, person_name, poi_name
from eval.generator.world import World

_POI_TEMPLATES = ("what do you know about {name}", "tell me about {name}", "who goes to {name}")
_PERSON_TEMPLATES = (
    "what do you know about {name}",
    "tell me about {name}",
    "where does {name} go",
)


def make_questions(worlds: Sequence[World], seeds: Sequence[int] = EVAL_SEEDS) -> list[Question]:
    questions: list[Question] = []
    for seed, world in zip(seeds, worlds, strict=True):
        questions.extend(_world_questions(seed, world))
    return questions


def _world_questions(seed: int, world: World) -> list[Question]:
    drafts = [*_poi_drafts(seed, world), *_person_drafts(seed, world)]
    return [replace(q, question_id=f"about_entity-{seed}-{i}") for i, q in enumerate(drafts)]


def _poi_drafts(seed: int, world: World) -> list[Question]:
    drafts: list[Question] = []
    for poi in world.pois:
        people = sorted({p for (p, poi_id) in world.visits if poi_id == poi.poi_id})
        if not people:
            continue
        first = next(ep for ep in world.episodes if ep.poi_id == poi.poi_id)
        for template in _POI_TEMPLATES:
            text = template.format(name=poi_name(poi.poi_id))
            drafts.append(
                Question(
                    "", "about_entity", text, "person_set", tuple(people), seed, None, first.month
                )
            )
    return drafts


def _person_drafts(seed: int, world: World) -> list[Question]:
    drafts: list[Question] = []
    for person_id in world.personas:
        pois = sorted({poi_id for (p, poi_id) in world.visits if p == person_id})
        if not pois:
            continue
        for template in _PERSON_TEMPLATES:
            text = template.format(name=person_name(person_id))
            drafts.append(
                Question("", "about_entity", text, "poi_set", tuple(pois), seed, person_id, None)
            )
    return drafts

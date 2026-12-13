"""Temporal-order questions: which of two places or people came first (ADR 0016, ticket 9.4).

Gold comes from the first episode at each POI or with each person. Two entities whose first
episode is the same episode have no order to ask about, so that pair is skipped.
"""

from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from itertools import combinations

from eval.generator.questions import Question, person_name, poi_name
from eval.generator.world import World, WorldEpisode

CATEGORY = "temporal_order"
Draft = tuple[str, tuple[str, ...], str]  # (text, gold, month "YYYY-MM")


def make_questions(worlds: Sequence[World], seeds: Sequence[int]) -> list[Question]:
    if len(worlds) != len(seeds):
        raise ValueError("need one seed per world")
    questions: list[Question] = []
    for seed, world in zip(seeds, worlds, strict=True):
        drafts = _poi_drafts(_first_seen(world, _pois_of)) + _person_drafts(
            _first_seen(world, _people_of)
        )
        for index, (text, gold, month) in enumerate(drafts):
            questions.append(
                Question(
                    question_id=f"{CATEGORY}-{seed}-{index}",
                    category=CATEGORY,
                    text=text,
                    gold_kind="text",
                    gold=gold,
                    world_seed=seed,
                    persona=None,
                    month=month,
                )
            )
    return questions


def _pois_of(episode: WorldEpisode) -> tuple[str, ...]:
    return (episode.poi_id,)


def _people_of(episode: WorldEpisode) -> tuple[str, ...]:
    return episode.person_ids


def _first_seen(
    world: World, members_of: Callable[[WorldEpisode], Iterable[str]]
) -> dict[str, datetime]:
    """Earliest episode start for each POI or person id."""
    first: dict[str, datetime] = {}
    for episode in world.episodes:
        for member in members_of(episode):
            first[member] = min(episode.start_utc, first.get(member, episode.start_utc))
    return first


def _ordered_pairs(ids: Sequence[str]) -> list[tuple[str, str]]:
    """Each unordered pair once. Flipping every other pair keeps "yes" and "no" golds balanced."""
    return [
        pair if i % 2 == 0 else (pair[1], pair[0])
        for i, pair in enumerate(combinations(sorted(ids), 2))
    ]


def _poi_drafts(first: dict[str, datetime]) -> list[Draft]:
    drafts: list[Draft] = []
    for a, b in _ordered_pairs(list(first)):
        earlier = a if first[a] < first[b] else b
        month = min(first[a], first[b]).strftime("%Y-%m")
        before = ("yes",) if earlier == a else ("no",)
        drafts.append((f"did I go to {poi_name(a)} before {poi_name(b)}", before, month))
        drafts.append((f"which came first, {poi_name(a)} or {poi_name(b)}", (earlier,), month))
    return drafts


def _person_drafts(first: dict[str, datetime]) -> list[Draft]:
    drafts: list[Draft] = []
    for a, b in _ordered_pairs(list(first)):
        if first[a] == first[b]:
            continue
        earlier = a if first[a] < first[b] else b
        month = min(first[a], first[b]).strftime("%Y-%m")
        text = f"who did I see first, {person_name(a)} or {person_name(b)}"
        drafts.append((text, (earlier,), month))
    return drafts

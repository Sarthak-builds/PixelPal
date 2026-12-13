"""Place choice from scored POI candidates (ADR 0018; spec 05, ticket 5.3).

Pure functions: no database, no coordinates. The caller passes distances only.
"""

import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from pixelpal.config import Settings

_MIN_EPISODES_FOR_PLACE_ROW = 2


class PlaceScoringConfig(BaseModel):
    """Start values from ADR 0018. Built from Settings (`places_*`) by `from_settings`."""

    model_config = ConfigDict(frozen=True)

    scale_m: float = 40.0
    min_score: float = 0.3
    min_lead: float = 0.1
    top_k: int = 3

    @classmethod
    def from_settings(cls, settings: Settings) -> "PlaceScoringConfig":
        return cls(
            scale_m=settings.places_scale_m,
            min_score=settings.places_min_score,
            min_lead=settings.places_min_lead,
            top_k=settings.places_top_k,
        )


class ScoredInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    poi_id: int
    name: str
    category: str
    distance_m: float
    locality: str | None = None


class PlaceChoice(BaseModel):
    model_config = ConfigDict(frozen=True)

    poi_id: int | None = None
    locality: str | None = None
    score: float


def score_candidate(distance_m: float, scale_m: float) -> float:
    """Score a POI by distance: 1.0 at the point, decaying with `scale_m`."""
    return math.exp(-distance_m / scale_m)


def choose_place(
    candidates: Sequence[ScoredInput], config: PlaceScoringConfig
) -> PlaceChoice | None:
    """Pick the top POI, else the locality alone, else nothing.

    The top POI wins when its score reaches `min_score` and leads the runner-up by `min_lead`.
    A lone candidate has a runner-up score of 0.
    """
    scored = sorted(
        ((score_candidate(c.distance_m, config.scale_m), c) for c in candidates),
        key=lambda pair: pair[0],
        reverse=True,
    )[: config.top_k]
    if not scored:
        return None
    top_score, top = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    if top_score >= config.min_score and top_score - second_score >= config.min_lead:
        return PlaceChoice(poi_id=top.poi_id, locality=top.locality, score=top_score)
    locality = next((c.locality for _, c in scored if c.locality is not None), None)
    if locality is None:
        return None
    return PlaceChoice(locality=locality, score=top_score)


def should_create_place_row(episode_count: int, user_named: bool) -> bool:
    """A `places` row exists after 2 or more episodes at the place, or when the owner names it."""
    return user_named or episode_count >= _MIN_EPISODES_FOR_PLACE_ROW

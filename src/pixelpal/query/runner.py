"""A small runner: each stage reads the state and returns only the keys it sets (ADR 0014)."""

from collections.abc import Sequence
from typing import cast

from pixelpal.query.types import QueryState, Stage


def run_stages(state: QueryState, stages: Sequence[Stage]) -> QueryState:
    """Run the stages in order and return a new state. The input is not changed."""
    current = cast(QueryState, dict(state))
    for stage in stages:
        current.update(cast(QueryState, stage(current)))
    return current

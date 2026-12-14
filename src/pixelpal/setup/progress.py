"""Progress counts and a time estimate for the indexing step (spec 12).

Pure services: the clock is passed in, so tests use a fake one and need no real time.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.jobs_common import (
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    STAGE_THUMB,
)

# Same order as the STAGE_* constants in jobs_common.py.
PIPELINE_STAGES: tuple[str, ...] = (
    STAGE_EXIF,
    STAGE_THUMB,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_DOCS,
    STAGE_PLACES,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
)

# Spec 12 grill answer: no estimate until a stage has finished this many photos.
MIN_SAMPLE_PHOTOS = 20
# Start values, not measured. The range is the middle estimate times these factors.
LOW_FACTOR = 0.7
HIGH_FACTOR = 1.5

_SECONDS_PER_MINUTE = 60
_SECONDS_PER_HOUR = 3600
_ROUND_MINUTES_STEP = 5


@dataclass(frozen=True)
class StageProgress:
    stage: str
    done: int
    failed: int
    total: int

    @property
    def pending_or_running(self) -> int:
        return self.total - self.done - self.failed


@dataclass(frozen=True)
class Estimate:
    low_seconds: float
    high_seconds: float


def read_progress(conn: sqlcipher3.Connection) -> list[StageProgress]:
    """Counts per stage, in pipeline order. A stage with no jobs gets zeros."""
    rows: list[tuple[str, str, int]] = conn.execute(
        load_sql("internal/select_job_progress.sql")
    ).fetchall()
    by_stage: dict[str, dict[str, int]] = {}
    for stage, status, count in rows:
        by_stage.setdefault(stage, {})[status] = count
    return [_stage_progress(stage, by_stage.get(stage, {})) for stage in PIPELINE_STAGES]


def _stage_progress(stage: str, statuses: Mapping[str, int]) -> StageProgress:
    return StageProgress(
        stage=stage,
        done=statuses.get("done", 0),
        failed=statuses.get("failed", 0),
        total=sum(statuses.values()),
    )


def overall_fraction(stages: Iterable[StageProgress]) -> float:
    """Done jobs over all jobs. Failed jobs count as not done. No jobs gives 0.0."""
    items = list(stages)
    total = sum(s.total for s in items)
    if total == 0:
        return 0.0
    return sum(s.done for s in items) / total


class Estimator:
    """Turns (time, finished photos) samples into a speed and a remaining-time range."""

    def __init__(self) -> None:
        self._samples: dict[str, list[tuple[float, int]]] = {}

    def record(self, stage: str, now: float, done: int) -> None:
        self._samples.setdefault(stage, []).append((now, done))

    def estimate(self, stage: str, remaining: int, now: float) -> Estimate | None:
        # Samples after `now` are ignored, so a clock that moves back cannot give a negative speed.
        samples = [s for s in self._samples.get(stage, []) if s[0] <= now]
        if len(samples) < 2:
            return None
        (first_time, first_done), (last_time, last_done) = samples[0], samples[-1]
        if last_done < MIN_SAMPLE_PHOTOS:
            return None
        elapsed = last_time - first_time
        if elapsed <= 0 or last_done <= first_done:
            return None
        speed = (last_done - first_done) / elapsed
        middle = remaining / speed
        return Estimate(low_seconds=middle * LOW_FACTOR, high_seconds=middle * HIGH_FACTOR)


def total_estimate(
    estimator: Estimator, stage_remaining: Mapping[str, int], now: float
) -> Estimate | None:
    """Sum of the stage estimates. None when a stage with work left has no estimate."""
    low = 0.0
    high = 0.0
    for stage, remaining in stage_remaining.items():
        if remaining <= 0:
            continue
        stage_estimate = estimator.estimate(stage, remaining, now)
        if stage_estimate is None:
            return None
        low += stage_estimate.low_seconds
        high += stage_estimate.high_seconds
    return Estimate(low_seconds=low, high_seconds=high)


def format_range(estimate: Estimate) -> str:
    if estimate.high_seconds < _SECONDS_PER_MINUTE:
        return "under a minute"
    if estimate.high_seconds < _SECONDS_PER_HOUR:
        low = _round_minutes(estimate.low_seconds)
        return _phrase(low, max(low, _round_minutes(estimate.high_seconds)), "minute")
    low_hours = max(1, round(estimate.low_seconds / _SECONDS_PER_HOUR))
    high_hours = max(low_hours, round(estimate.high_seconds / _SECONDS_PER_HOUR))
    return _phrase(low_hours, high_hours, "hour")


def _round_minutes(seconds: float) -> int:
    """Round to 5 minutes, never below 5. Estimates are rough, so exact minutes would look false."""
    step_seconds = _ROUND_MINUTES_STEP * _SECONDS_PER_MINUTE
    return max(_ROUND_MINUTES_STEP, _ROUND_MINUTES_STEP * round(seconds / step_seconds))


def _phrase(low: int, high: int, unit: str) -> str:
    if low == high:
        return f"about {low} {unit}" + ("" if low == 1 else "s")
    return f"about {low} to {high} {unit}s"

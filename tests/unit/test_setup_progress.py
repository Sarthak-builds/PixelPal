import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.jobs_common import STAGE_EXIF, STAGE_THUMB
from pixelpal.setup.progress import (
    MIN_SAMPLE_PHOTOS,
    PIPELINE_STAGES,
    Estimate,
    Estimator,
    StageProgress,
    format_range,
    overall_fraction,
    read_progress,
    total_estimate,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_conn() -> sqlcipher3.Connection:
    conn = connect_memory()
    migrate(conn, SQL_DIR / "schema")
    return conn


def add_job(conn: sqlcipher3.Connection, content_hash: str, stage: str, status: str) -> None:
    conn.execute(
        "insert into jobs (content_hash, stage, model_id, status, attempts, updated_at_utc)"
        " values (?, ?, 'test-v1', ?, 0, '2026-12-14T00:00:00Z')",
        (content_hash, stage, status),
    )


def test_progress_counts_per_stage_when_jobs_have_mixed_status() -> None:
    conn = make_conn()
    for i in range(2):
        add_job(conn, f"h{i}", STAGE_EXIF, "done")
    add_job(conn, "h2", STAGE_EXIF, "failed")
    add_job(conn, "h3", STAGE_EXIF, "pending")
    add_job(conn, "h0", STAGE_THUMB, "running")

    progress = {s.stage: s for s in read_progress(conn)}

    assert progress[STAGE_EXIF] == StageProgress(STAGE_EXIF, done=2, failed=1, total=4)
    assert progress[STAGE_EXIF].pending_or_running == 1
    assert progress[STAGE_THUMB].pending_or_running == 1
    assert [s.stage for s in read_progress(conn)] == list(PIPELINE_STAGES)


def test_overall_fraction_is_zero_when_no_jobs() -> None:
    conn = make_conn()

    assert overall_fraction(read_progress(conn)) == 0.0


def test_overall_fraction_is_done_over_total_when_some_done() -> None:
    conn = make_conn()
    add_job(conn, "h0", STAGE_EXIF, "done")
    add_job(conn, "h1", STAGE_EXIF, "pending")
    add_job(conn, "h0", STAGE_THUMB, "done")
    add_job(conn, "h1", STAGE_THUMB, "done")

    assert overall_fraction(read_progress(conn)) == 0.75


def test_estimate_is_none_when_fewer_than_20_photos() -> None:
    clock = FakeClock()
    estimator = Estimator()
    estimator.record(STAGE_EXIF, clock.now, 0)
    clock.advance(100)
    estimator.record(STAGE_EXIF, clock.now, MIN_SAMPLE_PHOTOS - 1)

    assert estimator.estimate(STAGE_EXIF, remaining=100, now=clock.now) is None


def test_estimate_range_when_speed_is_steady() -> None:
    clock = FakeClock()
    estimator = Estimator()
    estimator.record(STAGE_EXIF, clock.now, 0)
    clock.advance(100)
    estimator.record(STAGE_EXIF, clock.now, 50)  # 0.5 photos per second

    estimate = estimator.estimate(STAGE_EXIF, remaining=100, now=clock.now)

    # middle is 100 / 0.5 = 200 seconds
    assert estimate is not None
    assert estimate.low_seconds == pytest.approx(140.0)
    assert estimate.high_seconds == pytest.approx(300.0)


def test_estimate_is_none_when_speed_is_zero() -> None:
    clock = FakeClock()
    estimator = Estimator()
    estimator.record(STAGE_EXIF, clock.now, 30)
    clock.advance(100)
    estimator.record(STAGE_EXIF, clock.now, 30)

    assert estimator.estimate(STAGE_EXIF, remaining=100, now=clock.now) is None


def test_total_is_none_when_one_stage_has_no_estimate() -> None:
    clock = FakeClock()
    estimator = Estimator()
    estimator.record(STAGE_EXIF, clock.now, 0)
    clock.advance(100)
    estimator.record(STAGE_EXIF, clock.now, 50)
    estimator.record(STAGE_THUMB, clock.now, 5)  # too few photos for an estimate

    result = total_estimate(estimator, {STAGE_EXIF: 100, STAGE_THUMB: 100}, now=clock.now)

    assert result is None


def test_format_range_minutes_and_hours() -> None:
    assert format_range(Estimate(low_seconds=25 * 60, high_seconds=40 * 60)) == (
        "about 25 to 40 minutes"
    )
    assert format_range(Estimate(low_seconds=2 * 3600, high_seconds=3 * 3600)) == (
        "about 2 to 3 hours"
    )


def test_format_range_under_minute_when_high_is_below_60_seconds() -> None:
    assert format_range(Estimate(low_seconds=5.0, high_seconds=30.0)) == "under a minute"

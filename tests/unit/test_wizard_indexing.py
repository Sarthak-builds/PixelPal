"""Tests for the wizard indexing page (spec 12): start, pause, progress and continue."""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from conftest import Wizard
from wizard_fakes import FakeProcess

from pixelpal.db.connection import open_encrypted
from pixelpal.jobs_common import STAGE_EXIF, STAGE_FACES, STAGE_OCR
from pixelpal.setup.state import Step, initialise
from pixelpal.setup.worker import WorkerController

NOW_UTC = "2026-12-14T12:00:00Z"
TERMINATED = -15  # what FakeProcess.terminate sets as the exit code


class RecordingSpawner:
    """Keeps the command of each start, so a test can check what was run."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.started: list[FakeProcess] = []

    def start(self, args: Sequence[str], env: Mapping[str, str]) -> FakeProcess:
        self.commands.append(list(args))
        process = FakeProcess()
        self.started.append(process)
        return process


def _ticking_clock(step_seconds: int) -> Callable[[], datetime]:
    """A clock that moves forward on every call, so the estimator sees time pass."""
    start = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    calls = [0]

    def clock() -> datetime:
        calls[0] += 1
        return start + timedelta(seconds=step_seconds * calls[0])

    return clock


def _begin(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.INDEXING)


def _make_database(wizard: Wizard) -> None:
    initialise(wizard.ctx.settings(), wizard.keys)


def _add_jobs(wizard: Wizard, rows: Sequence[tuple[str, str]]) -> None:
    """Insert one photo and one job per (stage, status). Raw SQL is fine in test setup."""
    key = wizard.keys.get_key()
    assert key is not None
    conn = open_encrypted(wizard.ctx.settings().db_path, key)
    try:
        for index, (stage, status) in enumerate(rows):
            content_hash = f"hash{index:05d}"
            conn.execute(
                "insert into photos (content_hash, recorded_at) values (?, ?)",
                (content_hash, NOW_UTC),
            )
            conn.execute(
                "insert into jobs (content_hash, stage, model_id, status, updated_at_utc) "
                "values (?, ?, 'test-v1', ?, ?)",
                (content_hash, stage, status, NOW_UTC),
            )
        conn.commit()
    finally:
        conn.close()


def test_start_runs_the_worker_command_when_start_is_pressed(wizard: Wizard) -> None:
    _begin(wizard)
    spawner = RecordingSpawner()
    wizard.ctx.worker = WorkerController(spawner, ["pp-index-test"])
    r = wizard.client.post("/setup/indexing/start")
    assert r.status_code == 200
    assert spawner.commands == [["pp-index-test"]]


def test_pause_stops_the_process_when_pause_is_pressed(wizard: Wizard) -> None:
    _begin(wizard)
    wizard.client.post("/setup/indexing/start")
    r = wizard.client.post("/setup/indexing/pause")
    assert r.status_code == 200
    assert wizard.spawner.started[0].code == TERMINATED


def test_resume_starts_again_after_pause_when_resume_is_pressed(wizard: Wizard) -> None:
    _begin(wizard)
    wizard.client.post("/setup/indexing/start")
    wizard.client.post("/setup/indexing/pause")
    wizard.client.post("/setup/indexing/resume")
    assert len(wizard.spawner.started) == 2
    assert wizard.spawner.started[1].poll() is None


def test_progress_shows_counts_per_stage_when_jobs_exist(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(
        wizard,
        [(STAGE_EXIF, "done")] * 3 + [(STAGE_EXIF, "pending")] * 2 + [(STAGE_FACES, "done")],
    )
    text = wizard.client.get("/setup/indexing/progress").text
    assert "Reading dates and GPS" in text
    assert "3 of 5 photos" in text
    assert "Finding faces" in text


def test_progress_shows_not_started_when_no_database(wizard: Wizard) -> None:
    _begin(wizard)
    text = wizard.client.get("/setup/indexing/progress").text
    assert "Not started" in text


def test_no_estimate_shown_when_fewer_than_20_photos(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done")] * 5 + [(STAGE_EXIF, "pending")] * 5)
    wizard.ctx.clock = _ticking_clock(step_seconds=60)
    wizard.client.post("/setup/indexing/start")
    wizard.client.get("/setup/indexing/progress")
    text = wizard.client.get("/setup/indexing/progress").text
    assert "5 of 10 photos" in text
    assert "Time left" not in text


def test_continue_refused_while_jobs_are_pending(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done"), (STAGE_EXIF, "pending")])
    r = wizard.client.post("/setup/indexing/next", follow_redirects=False)
    assert r.status_code == 409
    assert wizard.ctx.current_step() is Step.INDEXING


def test_continue_advances_when_worker_finished_and_no_pending(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done")])
    wizard.client.post("/setup/indexing/start")
    wizard.spawner.started[0].code = 0
    r = wizard.client.post("/setup/indexing/next", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup/done"
    assert wizard.ctx.current_step() is Step.DONE


def test_failed_worker_shows_error_and_diagnostics_link(wizard: Wizard) -> None:
    _begin(wizard)
    wizard.client.post("/setup/indexing/start")
    wizard.spawner.started[0].code = 1
    text = wizard.client.get("/setup/indexing").text
    assert "Processing stopped with an error" in text
    assert 'href="/setup/diagnostics"' in text
    assert 'hx-post="/setup/indexing/resume"' in text


def test_progress_has_no_path_or_photo_id_when_jobs_exist(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done"), (STAGE_OCR, "failed")])
    db_path: Path = wizard.ctx.settings().db_path
    text = wizard.client.get("/setup/indexing/progress").text
    assert "hash0000" not in text
    assert str(db_path) not in text
    assert str(db_path.parent) not in text


def test_continue_allowed_when_worker_finished_and_some_jobs_wait_for_data(
    wizard: Wizard,
) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done"), (STAGE_EXIF, "pending")])
    wizard.client.post("/setup/indexing/start")
    wizard.spawner.started[0].code = 0
    page = wizard.client.get("/setup/indexing/progress").text
    assert "Continue" in page and "waiting for data" in page
    r = wizard.client.post("/setup/indexing/next", follow_redirects=False)
    assert r.status_code == 303 and wizard.ctx.current_step() is Step.DONE


def test_resume_is_shown_when_worker_failed_even_if_jobs_wait(wizard: Wizard) -> None:
    _begin(wizard)
    _make_database(wizard)
    _add_jobs(wizard, [(STAGE_EXIF, "done"), (STAGE_EXIF, "pending")])
    wizard.client.post("/setup/indexing/start")
    wizard.spawner.started[0].code = 1
    assert "Retry" in wizard.client.get("/setup/indexing/progress").text

"""Tests for the read-only jobs page (ticket 8.8). Rows are real, written through the writer."""

import re
from pathlib import Path
from typing import NamedTuple

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from seed import add_photo, h

from pixelpal.api.routes import jobs
from pixelpal.api.state import AppState

GB = 1024**3
STAMP = "2026-12-14T12:00:00Z"


class FakeUsage(NamedTuple):
    total: int
    used: int
    free: int


def add_job(state: AppState, content_hash: str, stage: str, status: str, attempts: int = 0) -> None:
    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into jobs (content_hash, stage, model_id, status, attempts, updated_at_utc)"
            " values (?, ?, 'test-v1', ?, ?, ?)",
            (content_hash, stage, status, attempts, STAMP),
        )

    state.writer.submit(work).result()


def stage_cells(html: str, stage: str) -> list[str]:
    """The number cells of one stage row, in column order."""
    row = re.search(rf"<td[^>]*>{stage}</td>(.*?)</tr>", html, re.S)
    assert row is not None
    return re.findall(r"<td[^>]*>\s*(\d+)\s*</td>", row.group(1))


def test_counts_by_stage_and_state_shown_when_jobs_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    for n in (1, 2, 3):
        add_photo(state, h(n), tmp_path)
    add_job(state, h(1), "exif", "done")
    add_job(state, h(2), "exif", "done")
    add_job(state, h(3), "exif", "failed", 3)
    add_job(state, h(1), "faces", "pending")
    html = client.get("/jobs").text
    # Columns: pending, running, done, failed, max attempts.
    assert stage_cells(html, "exif") == ["0", "0", "2", "1", "3"]
    assert stage_cells(html, "faces") == ["1", "0", "0", "0", "0"]


def test_free_disk_shown_when_page_loaded(client: TestClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "disk_usage", lambda _path: FakeUsage(100 * GB, 0, 5 * GB))
    assert "5.0 GB" in client.get("/jobs").text


def test_low_disk_warned_when_free_below_minimum(
    client: TestClient, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(jobs, "disk_usage", lambda _path: FakeUsage(100 * GB, 0, GB))
    assert 'class="warn"' in client.get("/jobs").text


def test_photo_total_shown_when_photos_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    add_photo(state, h(2), tmp_path)
    assert 'Photos: <span class="mono">2</span>' in client.get("/jobs").text


def test_page_has_no_forms_or_buttons_when_loaded(client: TestClient) -> None:
    response = client.get("/jobs")
    assert response.status_code == 200
    # The sidebar holds the theme and menu buttons, so the check covers the page content only.
    text = response.text.partition("<main>")[2]
    assert "<form" not in text
    assert "<button" not in text
    assert "hx-post" not in text


def test_failed_count_highlighted_when_failed_jobs_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    add_job(state, h(1), "thumb", "failed", 2)
    assert '<td class="error">1</td>' in client.get("/jobs").text


def test_page_needs_session_when_anonymous(anon: TestClient) -> None:
    assert anon.get("/jobs").status_code == 401

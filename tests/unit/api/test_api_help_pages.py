"""Data page (live counts) and the static help pages: FAQ, privacy, about."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from seed import add_photo, h

from pixelpal.api.state import AppState


@pytest.mark.parametrize("path", ["/data", "/faq", "/privacy", "/about"])
def test_page_opens_when_path_requested(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 200


def test_data_page_shows_photo_count_when_photos_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    for n in (1, 2, 3):
        add_photo(state, h(n), tmp_path)
    html = client.get("/data").text
    assert re.search(r"Photos</dt>\s*<dd[^>]*>3<", html)


def test_data_page_shows_zero_when_memory_is_empty(client: TestClient) -> None:
    html = client.get("/data").text
    assert re.search(r"Facts</dt>\s*<dd[^>]*>0<", html)


def test_faq_answers_are_collapsible_when_page_opens(client: TestClient) -> None:
    assert client.get("/faq").text.count("<details") >= 6


def test_privacy_names_local_storage_when_page_opens(client: TestClient) -> None:
    assert "127.0.0.1" in client.get("/privacy").text


def test_search_page_shows_counts_when_page_opens(client: TestClient) -> None:
    assert 'data-count="0"' in client.get("/").text

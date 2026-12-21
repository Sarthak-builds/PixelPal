"""Search page and answer card (ticket 8.4). Photos and text rows are seeded through the writer."""

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from seed import add_photo, h

from pixelpal.api.state import AppState
from pixelpal.perception.embedder import FakeEmbedder

EMBEDDER = FakeEmbedder()


def seed_text(state: AppState, content_hash: str, text: str, year: int = 2026) -> None:
    """A photo's OCR row and its image vector, as the index stages write them."""
    vector = EMBEDDER.embed_text([text])[0].astype(np.float32).tobytes()

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
            " recorded_at) values (?, ?, 'en', 'fake', 'fake-1', '2026-01-01T00:00:00Z')",
            (content_hash, text),
        )
        conn.execute(
            "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, ?, ?)",
            (content_hash, year, vector),
        )

    state.writer.submit(work).result()


def test_card_lists_sources_when_results_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    seed_text(state, h(1), "kayak")

    body = client.post("/card", data={"q": "kayak"}).text

    assert f"/thumb/{h(1)}" in body
    assert 'class="mono result-line"' in body and h(1)[:12] in body


def test_card_gives_reason_when_no_result(client: TestClient, state: AppState) -> None:
    body = client.post("/card", data={"q": "kayak"}).text

    assert 'class="empty"' in body
    assert "/thumb/" not in body


def test_page_size_follows_config_when_results_exceed_it(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    state.settings = state.settings.model_copy(update={"page_size": 2})
    for n in (1, 2, 3):
        add_photo(state, h(n), tmp_path)
        seed_text(state, h(n), "kayak")

    body = client.post("/card", data={"q": "kayak"}).text

    assert body.count("/thumb/") == 2


def test_empty_query_skips_pipeline_when_query_is_blank(
    client: TestClient, state: AppState
) -> None:
    def no_embedder() -> FakeEmbedder:
        raise AssertionError("the pipeline must not run for an empty query")

    state.embedder_factory = no_embedder

    r = client.post("/card", data={"q": "   "})

    assert r.status_code == 200 and "/thumb/" not in r.text


def test_sensitive_result_marked_when_photo_is_sensitive(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path, sensitive=True)
    seed_text(state, h(1), "kayak")

    body = client.post("/card", data={"q": "kayak"}).text

    assert 'chip sensitive">Sensitive' in body


def test_card_rejects_get_when_query_log_would_be_written(client: TestClient) -> None:
    assert client.get("/card", params={"q": "kayak"}).status_code == 405

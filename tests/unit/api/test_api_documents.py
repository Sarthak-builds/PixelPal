from pathlib import Path

from fastapi.testclient import TestClient
from seed import STAMP, add_photo, h

from pixelpal.api.state import AppState

# A fake 12-digit number with an invalid checksum. It must never reach a page or the DB.
RAW_NUMBER = "234567890123"
MASKED = "XXXX XXXX 9012"
OCR_TEXT = "UID XXXX XXXX 9012"


def seed_document(state: AppState, masked: str, photo_hashes: list[str], text: str) -> int:
    """Insert a document with photos and masked OCR text, through the writer (as the stage does)."""

    def work(conn):  # noqa: ANN001, ANN202
        cur = conn.execute(
            "insert into documents (doc_type, number_hmac, masked_number, recorded_at)"
            " values ('aadhaar', ?, ?, ?)",
            (f"hmac-{masked}", masked, STAMP),
        )
        doc_id = int(cur.lastrowid)
        for content_hash in photo_hashes:
            conn.execute("insert into document_photos values (?, ?)", (doc_id, content_hash))
            conn.execute(
                "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
                " recorded_at) values (?, ?, 'en', 'fake', 'fake-model', ?)",
                (content_hash, text, STAMP),
            )
        return doc_id

    return int(state.writer.submit(work).result())


def test_list_shows_masked_numbers_only(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path, sensitive=True)
    add_photo(state, h(2), tmp_path, sensitive=True)
    seed_document(state, MASKED, [h(1), h(2)], OCR_TEXT)
    text = client.get("/documents").text
    assert MASKED in text
    assert "aadhaar" in text
    assert "<td>2</td>" in text


def test_detail_shows_masked_text_and_blurred_thumbs(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path, sensitive=True)
    add_photo(state, h(2), tmp_path)
    doc_id = seed_document(state, MASKED, [h(1)], OCR_TEXT)
    text = client.get(f"/documents/{doc_id}").text
    assert OCR_TEXT in text
    assert 'class="mono"' in text
    assert f'src="/thumb/{h(1)}"' in text
    assert "Sensitive" in text
    assert client.get(f"/thumb/{h(1)}").content != client.get(f"/thumb/{h(2)}").content


def test_unknown_document_gives_404(client: TestClient) -> None:
    assert client.get("/documents/999").status_code == 404


def test_no_raw_id_number_in_pages(client: TestClient, state: AppState, tmp_path: Path) -> None:
    add_photo(state, h(1), tmp_path, sensitive=True)
    doc_id = seed_document(state, MASKED, [h(1)], OCR_TEXT)
    assert RAW_NUMBER not in client.get("/documents").text
    assert RAW_NUMBER not in client.get(f"/documents/{doc_id}").text


def test_reveal_form_present(client: TestClient, state: AppState, tmp_path: Path) -> None:
    add_photo(state, h(1), tmp_path, sensitive=True)
    doc_id = seed_document(state, MASKED, [h(1)], OCR_TEXT)
    text = client.get(f"/documents/{doc_id}").text
    assert 'hx-post="/reveal"' in text
    assert 'id="reveal-result"' in text
    assert f'name="document" value="{doc_id}"' in text
    assert 'type="password"' in text and 'name="pin"' in text

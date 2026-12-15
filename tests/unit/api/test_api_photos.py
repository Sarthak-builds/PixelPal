import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from seed import add_photo, h

from pixelpal.api.state import AppState


def test_thumb_served_when_hash_known(client: TestClient, state: AppState, tmp_path: Path) -> None:
    add_photo(state, h(1), tmp_path)
    r = client.get(f"/thumb/{h(1)}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"


def test_thumb_has_no_exif_when_served(client: TestClient, state: AppState, tmp_path: Path) -> None:
    add_photo(state, h(1), tmp_path)
    image = Image.open(io.BytesIO(client.get(f"/thumb/{h(1)}").content))
    assert not image.getexif()


@pytest.mark.parametrize(
    "bad",
    [
        "..%5c",
        "..%2f..%2fetc%2fpasswd",
        "%2e%2e%5c%2e%2e%5cwindows",
        "x" * 64,
        "a" * 63,
        "A" * 64,
        "c:%5cfile",
    ],
)
def test_only_404_when_id_is_path_like(client: TestClient, bad: str) -> None:
    assert client.get(f"/thumb/{bad}").status_code == 404
    assert client.get(f"/full/{bad}").status_code == 404


def test_404_when_hash_unknown(client: TestClient) -> None:
    assert client.get(f"/thumb/{h(9)}").status_code == 404
    assert client.get(f"/full/{h(9)}").status_code == 404


def test_full_streams_original_when_photo_is_plain(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    path = add_photo(state, h(2), tmp_path)
    assert client.get(f"/full/{h(2)}").content == path.read_bytes()

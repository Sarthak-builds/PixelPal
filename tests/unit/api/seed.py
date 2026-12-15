"""Insert fake rows through the writer. Rows are fakes, not mocks."""

import io
from pathlib import Path

from PIL import Image

from pixelpal.api.state import AppState
from pixelpal.perception.thumbs import make_thumbnail

STAMP = "2026-12-14T12:00:00Z"


def jpeg(colour: tuple[int, int, int] = (200, 30, 30), size: int = 64) -> bytes:
    out = io.BytesIO()
    image = Image.new("RGB", (size, size), colour)
    # A checkerboard, so a blur really changes the pixels (a flat image would not change).
    for x in range(size):
        for y in range(size):
            if (x // 4 + y // 4) % 2:
                image.putpixel((x, y), (255, 255, 255))
    image.save(out, "JPEG")
    return out.getvalue()


def h(n: int) -> str:
    return f"{n:064x}"


def add_photo(
    state: AppState,
    content_hash: str,
    folder: Path,
    *,
    taken: str | None = "2026-11-14T10:00:00Z",
) -> Path:
    path = folder / f"{content_hash[-6:]}.jpg"
    data = jpeg()
    path.write_bytes(data)
    thumb = make_thumbnail(data)

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, time_source, time_confidence,"
            " recorded_at) values (?, ?, 'exif', 1.0, ?)",
            (content_hash, taken, STAMP),
        )
        conn.execute(
            "insert into files values (?, ?, ?, 1, 'present', ?, ?)",
            (str(path), content_hash, len(data), STAMP, STAMP),
        )
        conn.execute(
            "insert into thumbnails (content_hash, size_px, jpeg, recorded_at)"
            " values (?, 256, ?, ?)",
            (content_hash, thumb, STAMP),
        )

    state.writer.submit(work).result()
    return path


def add_person_with_face(
    state: AppState, folder: Path, n: int, *, name: str | None = None, taken: str | None = None
) -> str:
    """A photo, one face on it, and a person that owns the face. Returns the photo hash."""
    content_hash = h(n)
    add_photo(state, content_hash, folder, taken=taken or f"2026-11-{n:02d}T10:00:00Z")

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into persons (id, display_name, visible, origin, recorded_at)"
            " values (?, ?, 1, 'model', ?)",
            (n, name, STAMP),
        )
        conn.execute(
            "insert into faces values (?, 0, 1, 1, 10, 10, 0.9, 64, 0.8, 1, ?, ?, 'test-model')",
            (content_hash, jpeg(size=48), STAMP),
        )
        conn.execute(
            "insert into face_assignments values (?, 0, ?, 'model', 0.9, 0, ?)",
            (content_hash, n, STAMP),
        )

    state.writer.submit(work).result()
    return content_hash

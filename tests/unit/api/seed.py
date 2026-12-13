"""Insert fake rows through the writer. Rows are fakes, not mocks."""

import io
from pathlib import Path

from PIL import Image

from pixelpal.api.state import AppState
from pixelpal.perception.thumbs import blur_thumbnail, make_thumbnail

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
    sensitive: bool = False,
    taken: str | None = "2026-11-14T10:00:00Z",
) -> Path:
    path = folder / f"{content_hash[-6:]}.jpg"
    data = jpeg()
    path.write_bytes(data)
    thumb = make_thumbnail(data)
    stored = blur_thumbnail(thumb, 12.0) if sensitive else thumb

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
            "insert into thumbnails (content_hash, size_px, jpeg, recorded_at, blurred)"
            " values (?, 256, ?, ?, ?)",
            (content_hash, stored, STAMP, int(sensitive)),
        )
        if sensitive:
            conn.execute(
                "insert into doc_detections values (?, 'other', 0.9, null, null, '[]', ?)",
                (content_hash, STAMP),
            )

    state.writer.submit(work).result()
    return path

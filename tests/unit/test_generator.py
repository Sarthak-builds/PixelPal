import json
from datetime import UTC, datetime
from pathlib import Path

from eval.generator.generate import generate, write_ground_truth

from pixelpal.perception.exif_time import resolve_time

MTIME = datetime(2026, 1, 1, tzinfo=UTC)


def test_generator_is_deterministic_when_seed_fixed() -> None:
    assert generate(seed=42, count=50) == generate(seed=42, count=50)
    assert generate(seed=42, count=50) != generate(seed=43, count=50)


def test_ground_truth_lists_every_photo(tmp_path: Path) -> None:
    photos = generate(seed=7, count=500)
    path = tmp_path / "ground_truth.jsonl"

    write_ground_truth(photos, path)

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 500
    assert {row["content_hash"] for row in rows} == {p.content_hash for p in photos}
    assert all(row["true_taken_at_utc"].endswith("Z") for row in rows)


def test_exif_resolves_to_true_time_when_exif_has_an_offset() -> None:
    photos = [p for p in generate(seed=1, count=200) if "OffsetTimeOriginal" in p.exif]
    assert photos  # the noise model must keep some complete EXIF

    for photo in photos:
        resolved = resolve_time(
            filename=photo.filename, exif=photo.exif, mtime_utc=MTIME, home_tz="Asia/Kolkata"
        )
        assert resolved.taken_at_utc == photo.true_taken_at_utc


def test_noise_is_present_when_gallery_is_large() -> None:
    photos = generate(seed=1, count=500)

    assert any(not p.exif for p in photos)  # some photos have no EXIF
    assert any("DateTimeOriginal" in p.exif and "OffsetTimeOriginal" not in p.exif for p in photos)

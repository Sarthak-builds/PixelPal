from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

pytestmark = pytest.mark.usefixtures("fast_scrypt")

NOW = "2026-12-13T12:00:00Z"
LAT = 12.345678
LON = 98.765432


class Cli:
    def __init__(self, tmp_path: Path, key_store: FakeKeyStore) -> None:
        self.path = tmp_path / "PixelPal" / "pixelpal.db"
        self.key_store = key_store
        self.runner = CliRunner()
        self.app: typer.Typer = make_app(lambda: key_store)
        assert self.runner.invoke(self.app, ["init"]).exit_code == 0

    def invoke(self, *args: str) -> tuple[int, str]:
        result = self.runner.invoke(self.app, list(args))
        return result.exit_code, result.output

    def seed(self, statements: list[tuple[str, tuple[object, ...]]]) -> None:
        assert self.key_store.key is not None
        conn: sqlcipher3.Connection = open_encrypted(self.path, self.key_store.key)
        try:
            for sql, args in statements:
                conn.execute(sql, args)
            conn.commit()
        finally:
            conn.close()


@pytest.fixture
def cli(tmp_path: Path, key_store: FakeKeyStore) -> Cli:
    return Cli(tmp_path, key_store)


def photo(name: str, at: str | None, *, gps: bool = True) -> tuple[str, tuple[object, ...]]:
    return (
        "insert into photos (content_hash, taken_at_utc, time_source, gps_lat, gps_lon,"
        " recorded_at) values (?, ?, 'exif_offset', ?, ?, ?)",
        (name, at, LAT if gps else None, LON if gps else None, NOW),
    )


def seed_places(cli: Cli) -> None:
    cli.seed(
        [
            photo("p1", "2026-05-01T09:00:00Z"),
            photo("p2", "2026-05-01T09:05:00Z"),
            photo("p3", "2026-05-02T09:00:00Z"),
            photo("p4", "2026-05-03T09:00:00Z"),
            photo("p5", "2026-05-04T09:00:00Z", gps=False),
            photo("p6", "2026-05-05T09:00:00Z", gps=False),
            (
                "insert into places (id, kind, poi_key, name, trust_tier, created_at_utc)"
                " values (7, 'poi', 'node/1', 'Blue Cafe', 'deterministic', ?)",
                (NOW,),
            ),
            (
                "insert into photo_places (content_hash, poi_key, locality, score, place_id)"
                " values ('p1', 'node/1', 'Hampi', 0.9, 7)",
                (),
            ),
            (
                "insert into photo_places (content_hash, poi_key, locality, score, place_id)"
                " values ('p2', 'node/1', 'Hampi', 0.9, 7)",
                (),
            ),
            (
                "insert into photo_places (content_hash, poi_key, locality, score, place_id)"
                " values ('p3', 'node/1', 'Hampi', 0.9, 7)",
                (),
            ),
            (
                "insert into photo_places (content_hash, poi_key, locality, score)"
                " values ('p4', null, 'Hampi', 0.5)",
                (),
            ),
            (
                "insert into episodes values (1, '2026-05-01T09:00:00Z', '2026-05-01T09:05:00Z', 2,"
                " 'deterministic', ?)",
                (NOW,),
            ),
            (
                "insert into episodes values (2, '2026-05-02T09:00:00Z', '2026-05-02T09:00:00Z', 1,"
                " 'deterministic', ?)",
                (NOW,),
            ),
            ("insert into episode_photos values (1, 'p1', 0)", ()),
            ("insert into episode_photos values (1, 'p2', 1)", ()),
            ("insert into episode_photos values (2, 'p3', 0)", ()),
        ]
    )


def test_places_lists_counts_without_coordinates_when_places_exist(cli: Cli) -> None:
    seed_places(cli)

    code, output = cli.invoke("places")

    assert code == 0
    assert "7  Blue Cafe  poi  episodes=2  photos=3" in output


def test_places_summary_counts_locality_only_and_none_when_photos_lack_places(cli: Cli) -> None:
    seed_places(cli)

    _, output = cli.invoke("places")

    assert "locality_only_photos=1  no_place_photos=2" in output


def test_episodes_lists_ids_and_counts_when_episodes_exist(cli: Cli) -> None:
    seed_places(cli)
    cli.seed(
        [
            (
                "insert into persons (id, visible, origin, recorded_at) values (1, 1, 'model', ?)",
                (NOW,),
            ),
            ("insert into episode_people values (1, 1, 2)", ()),
        ]
    )

    code, output = cli.invoke("episodes")

    assert code == 0
    assert (
        "1  start_utc=2026-05-01T09:00:00Z  end_utc=2026-05-01T09:05:00Z  photos=2"
        "  place=Blue Cafe  people=1"
    ) in output


def test_episodes_newest_first_when_limit_is_set(cli: Cli) -> None:
    seed_places(cli)

    _, full = cli.invoke("episodes")
    code, limited = cli.invoke("episodes", "--limit", "1")

    assert code == 0
    assert full.index("2  start_utc") < full.index("1  start_utc")
    assert limited.splitlines()[0].startswith("2  ")
    assert len(limited.strip().splitlines()) == 1


def test_commands_print_no_coordinates_when_photos_have_gps(cli: Cli) -> None:
    seed_places(cli)

    outputs = cli.invoke("places")[1] + cli.invoke("episodes")[1]

    for fragment in ("12.34", "98.76", "gps", "lat", "lon"):
        assert fragment not in outputs

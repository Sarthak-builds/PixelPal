from pathlib import Path

from places_fixture import FAR_AWAY, NEAR_CAFE, fake_reference
from scripts.build_reference import build_reference

from pixelpal.config import Settings
from pixelpal.perception.places import load_reference, lookup_locality, lookup_places

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "reference"


def test_built_file_answers_like_fixture_when_loaded(tmp_path: Path) -> None:
    out = tmp_path / "reference.sqlite"

    build_reference(FIXTURES / "geonames_fake.tsv", FIXTURES / "osm_fake.jsonl", out)

    built = load_reference(out)
    expected = fake_reference()
    settings = Settings()
    for point in (NEAR_CAFE, FAR_AWAY):
        got = lookup_places(point, built, settings=settings)
        want = lookup_places(point, expected, settings=settings)
        assert [(c.name, c.category, c.locality) for c in got] == [
            (c.name, c.category, c.locality) for c in want
        ]
        assert [round(c.distance_m, 6) for c in got] == [round(c.distance_m, 6) for c in want]
        assert lookup_locality(point, built, settings=settings) == lookup_locality(
            point, expected, settings=settings
        )


def test_build_keeps_only_india_places_and_named_listed_pois_when_source_has_others(
    tmp_path: Path,
) -> None:
    out = tmp_path / "reference.sqlite"

    build_reference(FIXTURES / "geonames_fake.tsv", FIXTURES / "osm_fake.jsonl", out)

    built = load_reference(out)
    assert sorted(x.name for x in built.localities) == ["Fakeville", "Farton", "Nowhereburg"]
    assert sorted(p.name for p in built.pois) == [
        "Fake Cafe",
        "Fake Diner",
        "Fake Gym",
        "Fake Hotel",
        "Fake Park",
    ]


def test_poi_key_survives_when_reference_is_rebuilt(tmp_path: Path) -> None:
    first = tmp_path / "first.sqlite"
    second = tmp_path / "second.sqlite"
    lines = (FIXTURES / "osm_fake.jsonl").read_text(encoding="utf-8").splitlines()
    reordered = tmp_path / "osm_reordered.jsonl"
    reordered.write_text("\n".join(reversed(lines)) + "\n", encoding="utf-8")

    build_reference(FIXTURES / "geonames_fake.tsv", FIXTURES / "osm_fake.jsonl", first)
    build_reference(FIXTURES / "geonames_fake.tsv", reordered, second)

    keys_first = {p.name: p.source_id for p in load_reference(first).pois}
    keys_second = {p.name: p.source_id for p in load_reference(second).pois}
    assert keys_first == keys_second
    assert keys_first["Fake Cafe"] == "node/9003"
    ids_first = {p.name: p.id for p in load_reference(first).pois}
    ids_second = {p.name: p.id for p in load_reference(second).pois}
    assert ids_first != ids_second  # the sequential id does renumber: it is no key

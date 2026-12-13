import json
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "src/pixelpal/query/data/festivals.json"
NAMES = {"diwali", "holi", "eid_al_fitr", "dussehra", "raksha_bandhan", "ganesh_chaturthi"}
YEARS = set(range(2018, 2031))
# Years left out because no reliable India-dated source was found.
MISSING = {"raksha_bandhan": {2018, 2019}, "ganesh_chaturthi": {2018}}


def _load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_festival_file_has_expected_keys_when_loaded() -> None:
    data = _load()
    assert data["version"] == 1
    assert data["note"]
    assert isinstance(data["festivals"], list)
    for row in data["festivals"]:
        assert {"name", "year", "date", "source"} <= set(row)
        assert row["name"] in NAMES


def test_every_row_has_https_source() -> None:
    for row in _load()["festivals"]:
        assert row["source"].startswith("https://")


def test_row_date_year_equals_year_when_parsed() -> None:
    for row in _load()["festivals"]:
        assert date.fromisoformat(row["date"]).year == row["year"]


def test_no_duplicate_name_year() -> None:
    keys = [(r["name"], r["year"]) for r in _load()["festivals"]]
    assert len(keys) == len(set(keys))


def test_each_festival_has_rows_for_every_sourced_year() -> None:
    rows = _load()["festivals"]
    for name in NAMES:
        years = {r["year"] for r in rows if r["name"] == name}
        assert years == YEARS - MISSING.get(name, set())

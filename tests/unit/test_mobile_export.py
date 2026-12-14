import json
import re
from pathlib import Path

import pytest
from scripts.export_mobile_fixtures import TEST_KEY_HEX, ExportResult, export

from pixelpal.db.connection import WrongKeyError, open_encrypted

INTENTS = ("who_with", "count_events", "last_seen_person", "where_was_i", "timeline")
# A 12-digit run that is not part of a longer hex string (content ids are hex hashes).
_RAW_ID_RUN = re.compile(r"(?<![0-9a-fA-F])\d{12}(?![0-9a-fA-F])")
_OTHER_KEY = "ab" * 32


@pytest.fixture(scope="module")
def exported(tmp_path_factory: pytest.TempPathFactory) -> ExportResult:
    return export(tmp_path_factory.mktemp("fixtures_a"), seed=1)


def _json(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def test_export_is_repeatable_when_seed_fixed(exported: ExportResult, tmp_path: Path) -> None:
    again = export(tmp_path / "again", seed=1)

    assert exported.manifest_path.read_bytes() == again.manifest_path.read_bytes()
    assert exported.knn_probes_path.read_bytes() == again.knn_probes_path.read_bytes()
    assert exported.plan_rows_path.read_bytes() == again.plan_rows_path.read_bytes()


def test_export_has_no_real_data_or_raw_id(exported: ExportResult) -> None:
    for path in (exported.manifest_path, exported.knn_probes_path, exported.plan_rows_path):
        assert _RAW_ID_RUN.search(path.read_text(encoding="utf-8")) is None, path.name


def test_encrypted_db_opens_only_with_test_key(exported: ExportResult) -> None:
    conn = open_encrypted(exported.db_path, TEST_KEY_HEX)
    conn.close()

    with pytest.raises(WrongKeyError):
        open_encrypted(exported.db_path, _OTHER_KEY)


def test_plan_rows_are_not_empty_when_intent_runs(exported: ExportResult) -> None:
    intents = _json(exported.plan_rows_path)["intents"]
    assert isinstance(intents, dict)
    for name in INTENTS:
        cases = intents[name]["cases"]
        assert len(cases) == 6, name
        assert any(case["rows"] for case in cases), name


def test_knn_probes_have_five_ids_when_exported(exported: ExportResult) -> None:
    probes = _json(exported.knn_probes_path)["probes"]
    assert isinstance(probes, list)
    assert len(probes) == 10
    for probe in probes:
        assert len(probe["expected_content_ids"]) == 5

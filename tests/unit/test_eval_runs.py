import json
from pathlib import Path

import pytest
from eval.runs import RunRecord, assert_clean_report, markdown_table, read_run, write_run

HEX_HASH = "a" * 64


def _record() -> RunRecord:
    return RunRecord(
        sha="abc1234",
        seed=7,
        tier=2,
        arm="A5",
        started_at_utc="2026-12-14T10:00:00Z",
        metrics={"recall_at_5": 0.75, "mrr": 0.5},
        model_hashes={"embedder": "sha256:deadbeef"},
    )


def _questions() -> list[dict[str, object]]:
    return [
        {"category": "count", "question_id": "q1", "score": 1.0, "correct": True},
        {"category": "when_last", "question_id": "q2", "score": 0.0, "correct": False},
    ]


def test_run_record_has_sha_seed_and_metrics(tmp_path: Path) -> None:
    json_path = write_run(_record(), _questions(), tmp_path)

    data = json.loads(json_path.read_text(encoding="utf-8"))

    assert json_path.name == "abc1234-7-A5.json"
    assert data["sha"] == "abc1234"
    assert data["seed"] == 7
    assert data["metrics"] == {"recall_at_5": 0.75, "mrr": 0.5}


def test_run_jsonl_has_one_line_per_question(tmp_path: Path) -> None:
    write_run(_record(), _questions(), tmp_path)

    jsonl_path = tmp_path / "abc1234-7-A5.run.jsonl"
    lines = jsonl_path.read_text(encoding="utf-8").splitlines()

    assert len(lines) == 2
    assert json.loads(lines[0]) == {
        "category": "count",
        "question_id": "q1",
        "score": 1.0,
        "correct": True,
    }


def test_read_run_returns_same_record(tmp_path: Path) -> None:
    json_path = write_run(_record(), _questions(), tmp_path)

    assert read_run(json_path) == _record()


@pytest.mark.parametrize(
    "text",
    [
        f"hash {HEX_HASH} in report",
        "windows path C:\\Users\\me\\files in report",
        "posix path /Users/me/files in report",
        "phone 123456789012 in report",
    ],
)
def test_report_has_no_content_hash_or_path(text: str) -> None:
    with pytest.raises(ValueError):
        assert_clean_report(text)


def test_clean_report_passes_for_plain_table() -> None:
    table = markdown_table(["category", "score"], [["count", 0.5], ["when_last", 0.25]])

    assert_clean_report(table)
    assert table.splitlines()[0] == "| category | score |"

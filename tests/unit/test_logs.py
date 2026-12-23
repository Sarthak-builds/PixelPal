import json
import logging

from pixelpal.logs import JsonFormatter


def test_log_line_is_json_with_hash_and_stage_when_a_job_fails() -> None:
    record = logging.LogRecord(
        "pixelpal.worker", logging.WARNING, "workers.py", 1, "job failed", None, None
    )
    record.content_hash = "ab" * 32
    record.stage = "parse"
    record.error = "ValueError"

    line = JsonFormatter().format(record)

    parsed = json.loads(line)  # one line, valid JSON
    assert "\n" not in line
    assert parsed["level"] == "WARNING"
    assert parsed["message"] == "job failed"
    assert (parsed["content_hash"], parsed["stage"], parsed["error"]) == (
        "ab" * 32,
        "parse",
        "ValueError",
    )

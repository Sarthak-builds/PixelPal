"""Structured logging: one JSON object per line (ADR 0010).

Records carry hashes, stage names, error types and timings. Callers never pass paths.
"""

import json
import logging
from datetime import UTC, datetime

_FIELDS = ("content_hash", "stage", "error", "reason")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, str] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _FIELDS:
            if hasattr(record, field):
                entry[field] = str(getattr(record, field))
        return json.dumps(entry)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("pixelpal")
    root.handlers = [handler]
    root.setLevel(logging.INFO)

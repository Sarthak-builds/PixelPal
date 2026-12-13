"""Time values are stored as UTC text in ISO 8601 form (ADR 0006)."""

from datetime import UTC, datetime


def utc_text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

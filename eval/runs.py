"""Run records, JSON and JSONL writers, and the markdown report guard shared by the evals.

Reports are committed, so the guard refuses anything that looks like a content hash,
a local path, or a 12-digit number (a raw ID number). Nothing private is printed.
"""

import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_OUT_DIR = Path("eval/results")
RUN_QUESTION_FIELDS = ("category", "question_id", "score", "correct")

_FORBIDDEN: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("content hash", re.compile(r"\b[0-9a-fA-F]{64}\b")),
    ("windows path", re.compile(r"\b[A-Za-z]:[\\/]")),
    ("posix path", re.compile(r"(?:^|[\s`(\"'=])/[\w.-]+/")),
    ("12-digit number", re.compile(r"(?<!\d)\d{12}(?!\d)")),
)


@dataclass(frozen=True)
class RunRecord:
    sha: str
    seed: int
    tier: int
    arm: str
    started_at_utc: str
    metrics: dict[str, float] = field(default_factory=dict)
    model_hashes: dict[str, str] = field(default_factory=dict)


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    return out.stdout.strip() or "unknown"


def write_run(
    record: RunRecord,
    questions: Sequence[Mapping[str, object]],
    out_dir: Path = DEFAULT_OUT_DIR,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{record.sha}-{record.seed}-{record.arm}"
    json_path = out_dir / f"{stem}.json"
    jsonl_path = out_dir / f"{stem}.run.jsonl"
    json_path.write_text(json.dumps(asdict(record), indent=2, sort_keys=True), encoding="utf-8")
    lines = [json.dumps({k: q[k] for k in RUN_QUESTION_FIELDS}, sort_keys=True) for q in questions]
    jsonl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path


def read_run(path: Path) -> RunRecord:
    data = json.loads(path.read_text(encoding="utf-8"))
    return RunRecord(
        sha=data["sha"],
        seed=data["seed"],
        tier=data["tier"],
        arm=data["arm"],
        started_at_utc=data["started_at_utc"],
        metrics=data["metrics"],
        model_hashes=data["model_hashes"],
    )


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def assert_clean_report(text: str) -> None:
    for kind, pattern in _FORBIDDEN:
        if pattern.search(text):
            # The match itself is not echoed: it may be the private value.
            raise ValueError(f"report contains a {kind}")

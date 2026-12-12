"""Load SQL text from the repo's sql/ folder (CLAUDE.md section 8: no inline SQL)."""

from pathlib import Path

SQL_DIR = Path(__file__).resolve().parents[3] / "sql"


def load_sql(relative: str) -> str:
    return (SQL_DIR / relative).read_text(encoding="utf-8")

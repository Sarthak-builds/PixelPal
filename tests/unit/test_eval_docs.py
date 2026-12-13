import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "docs" / "eval-reports"


def test_hypotheses_file_lists_h1_to_h6_when_phase_09_is_built() -> None:
    text = (REPORTS / "09-hypotheses.md").read_text(encoding="utf-8")
    assert all(f"| H{n} |" in text for n in range(1, 7))


def test_overview_links_a_committed_report_when_a_metric_is_filled() -> None:
    overview = (ROOT / "context" / "project-overview.md").read_text(encoding="utf-8")
    rows = overview.split("## Success criteria")[1].split("## Core user flows")[0].splitlines()
    filled = [r for r in rows if r.startswith("| ") and "| not measured |" not in r]
    metric_rows = [r for r in filled if "Target" not in r and not r.startswith("|---")]
    assert metric_rows
    for row in metric_rows:
        links = re.findall(r"\]\(eval-reports/([^)]+)\)", row)
        assert links, row
        assert all((REPORTS / name).is_file() for name in links), row

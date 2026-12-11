#!/usr/bin/env python3
"""PreToolUse hook (Edit|Write|MultiEdit). Blocks test deletion and skip markers."""
import json
import os
import re
import sys
from pathlib import Path

TEST_PATH = re.compile(
    r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|\.(test|spec)\.(ts|tsx|js|jsx)$"
)
TEST_DEF = re.compile(r"^\s*(?:async\s+)?def\s+test_|(?<![\w.])(?:it|test)\s*\(", re.M)
SKIP = re.compile(
    r"pytest\.mark\.(?:skip|skipif|xfail)|pytest\.skip\(|unittest\.skip|"
    r"\b(?:it|test|describe)\.(?:skip|only|todo)\b|\bxit\s*\(",
)


def block(msg: str) -> None:
    print(f"BLOCKED by protect_tests: {msg}", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    ti = data.get("tool_input") or {}
    fp = ti.get("file_path")
    if not fp:
        sys.exit(0)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    path = Path(fp)
    path = (path if path.is_absolute() else root / path).resolve()
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        sys.exit(0)  # outside the project
    if not TEST_PATH.search(rel):
        sys.exit(0)

    tool = data.get("tool_name", "")
    if tool == "Write":
        old = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""
        new = ti.get("content", "")
    elif tool == "MultiEdit":
        edits = ti.get("edits") or []
        old = "\n".join(e.get("old_string", "") for e in edits)
        new = "\n".join(e.get("new_string", "") for e in edits)
    else:
        old = ti.get("old_string", "")
        new = ti.get("new_string", "")

    if len(TEST_DEF.findall(new)) < len(TEST_DEF.findall(old)):
        block(f"edit to {rel} removes tests. Never delete or weaken a test.")
    if len(SKIP.findall(new)) > len(SKIP.findall(old)):
        block(f"edit to {rel} adds a skip/xfail/only marker. Fix the test instead.")
    sys.exit(0)


if __name__ == "__main__":
    main()

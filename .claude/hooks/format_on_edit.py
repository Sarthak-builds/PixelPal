#!/usr/bin/env python3
"""PostToolUse hook (Edit|Write|MultiEdit). Format + lint the edited file.
Does nothing while the tool chain is not installed. Exit 2 = lint errors remain."""
import json
import os
import subprocess
import sys
from pathlib import Path


def find_tool(root: Path, candidates: list[str]) -> str | None:
    for c in candidates:
        p = root / c
        if p.exists():
            return str(p)
    return None


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    fp = (data.get("tool_input") or {}).get("file_path")
    if not fp:
        sys.exit(0)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    path = Path(fp)
    path = (path if path.is_absolute() else root / path).resolve()
    if not path.exists():
        sys.exit(0)
    try:
        path.relative_to(root)
    except ValueError:
        sys.exit(0)

    out = ""
    if path.suffix == ".py":
        ruff = find_tool(root, [".venv/Scripts/ruff.exe", ".venv/bin/ruff"])
        if not ruff or not (root / "pyproject.toml").exists():
            sys.exit(0)
        run([ruff, "format", str(path)], root)
        res = run([ruff, "check", "--fix", str(path)], root)
        if res.returncode != 0:
            out = res.stdout + res.stderr
    elif path.suffix in {".ts", ".tsx", ".js", ".jsx"}:
        biome = None
        for base in [root, root / "frontend"]:
            biome = find_tool(base, ["node_modules/.bin/biome.cmd", "node_modules/.bin/biome"])
            if biome:
                root = base
                break
        if not biome:
            sys.exit(0)
        res = run([biome, "check", "--write", str(path)], root)
        if res.returncode != 0:
            out = res.stdout + res.stderr
    if out:
        print(out, file=sys.stderr)
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()

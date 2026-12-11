#!/usr/bin/env python3
"""PreToolUse hook (Bash). Exit 2 = block, message on stderr."""
import json
import os
import re
import shlex
import subprocess
import sys

PROTECTED = {"main", "master"}


def block(msg: str) -> None:
    print(f"BLOCKED by guard_bash: {msg}", file=sys.stderr)
    sys.exit(2)


def current_branch() -> str:
    try:
        out = subprocess.run(
            ["git", "symbolic-ref", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
            cwd=os.environ.get("CLAUDE_PROJECT_DIR") or None,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def split_commands(cmd: str) -> list[str]:
    return [s.strip() for s in re.split(r"&&|\|\||;|\n", cmd) if s.strip()]


def tokens(segment: str) -> list[str]:
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def has_short_flag(args: list[str], letter: str) -> bool:
    return any(a.startswith("-") and not a.startswith("--") and letter in a[1:] for a in args)


def check_git_push(args: list[str]) -> None:
    rest = args[args.index("push") + 1:]
    flags = [a for a in rest if a.startswith("-")]
    pos = [a for a in rest if not a.startswith("-")]
    if any(f.startswith("--force") or f == "-f" for f in flags) or has_short_flag(flags, "f"):
        block("force push is not allowed.")
    if any(p.startswith("+") for p in pos):
        block("force push (+ref) is not allowed.")
    for p in pos[1:]:
        dest = p.split(":")[-1].removeprefix("refs/heads/")
        if dest in PROTECTED:
            block("push to main/master is not allowed. Use a feature branch.")
    if len(pos) < 2 and current_branch() in PROTECTED:
        block("push without explicit remote+branch while on main is not allowed.")


def check_segment(seg: str) -> None:
    t = tokens(seg)
    if not t:
        return
    if t[0] == "git" or "git" in t[:3]:
        g = t[t.index("git"):]
        sub = next((a for a in g[1:] if not a.startswith("-")), "")
        args = g[g.index(sub) + 1:] if sub else []
        if "--no-verify" in g or (sub == "commit" and has_short_flag(args, "n")):
            block("--no-verify is not allowed.")
        if sub == "push":
            check_git_push(g)
        if sub == "reset" and "--hard" in args:
            block("git reset --hard is not allowed.")
        if sub == "clean" and (has_short_flag(args, "f") or "--force" in args):
            block("git clean -f is not allowed.")
        if sub == "branch" and ("-D" in args or "--delete" in args and "--force" in args):
            block("git branch -D is not allowed.")
        if sub in {"checkout", "restore"} and "." in args:
            block(f"git {sub} . would discard all changes.")
    if t[0] == "rm":
        flags = [a for a in t[1:] if a.startswith("-")]
        recursive = has_short_flag(flags, "r") or has_short_flag(flags, "R") or "--recursive" in flags
        force = has_short_flag(flags, "f") or "--force" in flags
        if recursive and force:
            block("rm -rf is not allowed.")
    if t[0].lower() in {"remove-item", "ri", "rd", "rmdir", "del"}:
        low = [a.lower() for a in t[1:]]
        if "-recurse" in low and "-force" in low:
            block("recursive forced delete is not allowed.")
    if t[0].lower() in {"cat", "type", "more", "less", "head", "tail", "get-content", "gc", "bat"}:
        for a in t[1:]:
            base = a.replace("\\", "/").split("/")[-1]
            if re.fullmatch(r"\.env(\..+)?", base) and base != ".env.example":
                block("reading .env files is not allowed.")


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cmd = (data.get("tool_input") or {}).get("command", "")
    if not cmd:
        sys.exit(0)
    if re.search(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(sh|bash|zsh)\b", cmd) or re.search(
        r"\b(iwr|irm|invoke-webrequest|invoke-restmethod)\b[^|]*\|\s*(iex|invoke-expression)\b",
        cmd, re.I,
    ):
        block("download piped to a shell is not allowed.")
    for seg in split_commands(cmd):
        for sub in seg.split("|"):
            check_segment(sub.strip())
    sys.exit(0)


if __name__ == "__main__":
    main()

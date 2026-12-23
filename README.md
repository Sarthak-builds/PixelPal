# PixelPal

[![ci](https://github.com/Sarthak-builds/PixelPal/actions/workflows/ci.yml/badge.svg)](https://github.com/Sarthak-builds/PixelPal/actions/workflows/ci.yml)

A local, private memory for your files. The goal: ask which file, who, when and which version, and get an answer with its sources.

Everything stays on your computer in one encrypted file. There is no cloud service and no local LLM in release 1. English only, Windows first.

> **Status: early. You cannot search files yet.** The encrypted database, the job queue, the fact store and the web and launcher shells exist. Scanning and parsing come next. No quality number is measured for files.

## Plan

| Phase | What it adds |
|---|---|
| 17 | Scan, parse, redact secrets, store |
| 18 | Search by meaning and by words |
| 19 | Facts: mentions, versions, duplicates, dates, work sessions |
| 20 | Forget, correct, undo, quality gates |
| 21 | Launcher, web UI, read-only MCP server (release 1) |
| 22, 23 | File organiser; SDK and LangGraph store (release 2) |
| 24 | Images and photos |

The photo product that came before is in the tag `archive/photo-people-core-v1` (see [docs/archive.md](docs/archive.md)).

## Run it from source

Needs Windows, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Sarthak-builds/PixelPal.git
cd PixelPal
uv sync
uv run pp init     # creates the encrypted database; shows the recovery code once
uv run pp serve    # opens http://127.0.0.1:8000
```

| Task | Command |
|---|---|
| Check this machine | `uv run pp doctor` |
| Back up, restore the key | `uv run pp backup`, `uv run pp recover` |
| Launcher (hotkey window) | `uv sync --extra launcher`, then `uv run pp launcher` |
| Unit tests | `uv run pytest -m "not integration"` |

## Read more

[Overview](context/project-overview.md) · [Architecture](context/architecture.md) · [Decisions](context/adr/)

# PixelPal

[![ci](https://github.com/Sarthak-builds/PixelPal/actions/workflows/ci.yml/badge.svg)](https://github.com/Sarthak-builds/PixelPal/actions/workflows/ci.yml)

A private memory for your own photo gallery. Ask "who was I with at the cafe on Monday?" or "how many times did I go to the gym in November?" and get an answer with the photos behind it.

Everything stays on your computer in one encrypted file. There is no cloud service, and no LLM in the default path.

**Site:** <https://pixelpal-site.vercel.app>

> **Status: working, in testing.** Indexing, people, places, events, questions, corrections, deletion and the web app are built. **Every quality number below comes from synthetic data.** Accuracy on a real gallery is not measured yet. Windows only, run from source.

## Why not just vector search?

Gallery search finds photos by how they look. It cannot count visits or tell you when you last saw someone. PixelPal groups photos into **episodes** (who, where, when) and answers those questions with SQL.

```mermaid
flowchart LR
  P[Photo folders] --> S[Scan<br/>time, location, thumbnails]
  S --> F[Faces<br/>YuNet + SFace]
  S --> E[Image embeddings<br/>EmbeddingGemma]
  F --> M[People, places,<br/>episodes, facts]
  S --> M
  M --> D[(Encrypted SQLite)]
  E --> D
  D --> Q[Question parser<br/>+ SQL]
  Q --> A[Answer with source photos]
  U[Your corrections] --> M
```

## Results on synthetic data

From a generated gallery with 3 seeds and 500 photos each. Hypotheses were [written down before the run](docs/eval-reports/09-hypotheses.md), and the ones that failed are reported too.

| Question type | Score | Test questions |
|---|---|---|
| Who was I with? | 0.973 | 183 |
| How many times? | 0.971 | 204 |
| When did I last...? | 0.827 | 81 |
| About a person or place | 0.545 | 39 |
| Correctly saying "I don't know" | 0.786 (target 0.9, **missed**) | 42 |
| Facts that changed over time | 0.000 (**not supported yet**) | 81 |

A plain vector search scored 0 on the first three. That is not a close contest: it returns photos, not counts or dates, and this run used a stand-in embedder instead of the real model. The run was made before document search was removed from the project, so those rows are left out. Full report: [09-evaluation.md](docs/eval-reports/09-evaluation.md).

**Safety checks on the same data:** every traced answer led back to its photos (22 of 22), and nothing was left in the database after a photo was deleted.

**Speed problem:** image search over 100,000 vectors took about 2.5 seconds at p95 on a laptop, against a target of 0.15 seconds ([report](docs/eval-reports/knn-latency-100k.md)).

## What makes it different

- **Every answer has sources.** `pp explain` traces an answer back to the photos.
- **Your corrections win.** Rename, merge or split people, and the change survives re-indexing.
- **Real deletion.** `pp forget` removes a photo or person and everything derived from them. Existing backups are separate files, so handle those yourself.
- **English and Hinglish questions.**

## Run it

Needs Windows, Python 3.12 and [uv](https://docs.astral.sh/uv/). An NVIDIA GPU is the default for image embeddings (developed on a 4 GB RTX 2050).

```bash
git clone https://github.com/Sarthak-builds/PixelPal.git
cd PixelPal
uv sync --extra faces --extra embed
uv run pp serve        # opens http://127.0.0.1:8000 and the setup wizard
```

PixelPal **never downloads models itself**. Get these first; the wizard checks that they are in place:

- `google/embeddinggemma-2` from Hugging Face
- the YuNet and SFace ONNX files from OpenCV, with their locations set in `PP_FACES_YUNET_PATH` and `PP_FACES_SFACE_PATH`

Place names also need a local reference file, built with `scripts/build_reference.py` and set in `PP_PLACES_REFERENCE_PATH`.

| Task | Command |
|---|---|
| Scan and index photos | `uv run pp scan` then `uv run pp index` |
| Ask a question | `uv run pp ask "who was I with last Monday?"` |
| Show an answer's sources | `uv run pp explain answer <id>` |
| Delete a photo or person | `uv run pp forget photo <id>` |
| Unit tests | `uv run pytest -m "not integration"` |
| Synthetic evaluation | `uv run pp eval --tier 2` |

## Privacy

Face data is sensitive. It is stored only in the encrypted database on your machine. Index only photos you have the right to use.

## Read more

[Overview](context/project-overview.md) · [Architecture](context/architecture.md) · [Decisions](context/adr/) · [Evaluation reports](docs/eval-reports/)

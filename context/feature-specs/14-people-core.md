# 14 — People core (remove documents, text, PIN, embeddings)
- status: in build 2026-12-14 (owner approved the plan: archive first, then hard removal)
- branch: phase/14-people-core (from phase/12-onboarding, which holds the wizard and the new UI)
- adr: 0025 (people core); supersedes 0017 and parts of 0014, 0015 for the main line

## Goal
A smaller, focused app: faces, people, places, events and time. Remove everything about documents, text reading, the PIN and blurred photos. The embedding model stays (search by meaning). Keep the archive tag so the work can return.

## Scope
In: delete code, tests, SQL and docs of the removed parts; add one migration that drops their tables; update the wizard, the web UI, the CLI, the eval gates, and the docs.
Out: new features. Making face grouping better comes after (ticket 14.5 plan).
Order matters: each ticket ends with ruff, mypy and the full unit suite green. A test is deleted only together with the feature it tests, never to hide a failure (CLAUDE.md §9).

## Tickets
- 14.1 PIN, reveal, sensitive photos, documents UI and routes, wizard PIN step. Forget uses a typed word only.
- 14.2 OCR stage, document stage, ID-number masking and tags, text storage and text search, the `ocr` extra.
- 14.3 Text embedding of photo text (`embed_txt`, `vec_txt`) and the document prototype. The image embedding, query embedding, intent fallback and meaning search stay. The wizard Models step checks the face models and the embedder.
- 14.4 Migration dropping unused tables; eval modules and gates; `pp` commands (`docs`, `doc`, `pin`); docs, glossary, overview, tracker.
- 14.5 (later, after the cut) sharper face grouping, places and events.

## Acceptance criteria
- Given a gallery, when indexed, then exif, thumb, faces, image embedding, places and the people steps run; no OCR, no document, no text-embedding stage exists.
- Given the wizard, when walked through, then it has no PIN step and checks the face models and the embedder.
- Given a fresh install, when set up, then `rapidocr` is not needed (the `ocr` extra is gone).
- Given the repo, when searched, then no code path mentions document types, ID numbers, or OCR text.
- Given the archive tag, when checked out, then the removed work is intact.
- Given ruff, mypy and the unit suite, then all pass.

## Done
All criteria green; owner runs the wizard on the 880 photos; tracker, overview, glossary updated.

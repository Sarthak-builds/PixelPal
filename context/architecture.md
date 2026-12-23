# PixelPal — Architecture

Source: research report (Dec 2026), kept in the owner's files. A choice is **final** when an ADR in `adr/` records it (ADRs 0001–0016 exist). A choice with no ADR is still **proposed**. Items marked **[unverified]** need a spike. Parameters marked *start value* are engineering guesses to tune.
Reasons for choices go to `adr/`. Acceptance criteria go to `feature-specs/`. UI goes to `design.md`.

> **Archived (ADR 0025):** OCR, documents and ID masking, the PIN and reveal, the sensitive tier, and text embedding of photos. The code is in tag `archive/documents-and-text-v1`. See `docs/archive.md`.

## File memory architecture (ADR 0026 to 0032)
From 2026-12-24 the target is a file memory. Sections 0 to 12 below describe the photo era; phase 16 removed that code. Where they disagree with this block, this block wins.

**Pipeline** (one job per stage, keyed by `(content_hash, stage, model_id)`):
`scan → parse → redact → chunk → embed + FTS → extract facts → query / forget / organise`

| Stage | Module (new) | Pure? | Tool |
|---|---|---|---|
| scan | `files/scanner.py`, `files/roots.py` | needs OS | file id + content hash; roots and excludes (ADR 0029, 0030) |
| parse | `parse/` | yes, no DB | MarkItDown, `pypdfium2` text-layer test, tree-sitter for code; `needs_ocr` for scans |
| redact | `redact/` | yes, no DB | skip list and patterns from config (ADR 0029) |
| chunk | `chunk/` | yes, no DB | heading split, tree-sitter for code, parent-child, breadcrumb prefix |
| embed | `embed/` behind a Protocol | model call | `gte-modernbert-base` int8 ONNX, CPU (ADR 0031) |
| facts | `memory/` (only writer of L1–L4) | rules | metadata, regex, GLiNER; predicates `mentions`, `version_of`, `duplicate_of`, `dated`, `work_session` (ADR 0028) |
| query | `query/` | reads | rule router, FTS5 + `sqlite-vec` with RRF (k = 60), optional reranker pack |
| organise | `organiser/` | writes files | plan, dry-run, approval, quarantine, undo journal (ADR 0030); release 2 |
| interfaces | `api/`, `launcher/`, `mcp/` | no business logic | FastAPI + HTMX; hotkey box; read-only MCP |

**Layers.** L0 observations (one row per file version) → chunks (redacted text, vectors, FTS) → L1 entities → L2 facts (two timelines, trust tier, source span) → L3 derivations and lineage → L4 corrections and audit. Derived rows are rebuildable from L0 plus corrections.

**Rules kept from the photo era.** `parse/`, `redact/`, `chunk/` have no DB access. Only `memory/` writes L1–L4. SQL lives in `sql/`, parameterised. An LLM never writes memory rows or SQL. File text is data, never instructions. Forget must pass the physical sweep (shadow tables, WAL, canary).

**Test seam (one).** A synthetic file tree in a temp folder, a fake embedder, and the service layer plus CLI out. MCP, SDK, store and UI call the same service layer and get thin contract tests only. Real models run in `integration` tests.

**Stack facts and limits.** Sizes, licences, and what is `not measured` are in `research_notes/Local file memory graph strategy/stack_local_size_pipeline.md` and `embedder_choice.md`. No CPU speed or RAM figure exists yet for any model. `sqlite-vec` delete behaviour (needed for forget) is not verified; phase 20 checks it before the forget code is written.

## 0. Concept map (learning)
| Concept | Source | Built in |
|---|---|---|
| Adaptive gap rule for event boundaries | PhotoTOC TR-2002-17 | `memory/episodes.py` (phase 05) |
| Incremental core-point face clustering | Immich facial recognition | `memory/faces_assign.py` (phase 03) |
| Canonical exemplars per person | Apple ML, "Recognizing people in photos" | `memory/faces_assign.py` (phase 03) |
| Bi-temporal facts, interval closure | Zep/Graphiti paper | `memory/facts.py` (phase 06) |
| Junk-memory feedback loop and trust firewall | Mem0 issue #4573 | `memory/predicates.py`, all extractors (phase 06) |
| Lineage and provenance | design | `memory/provenance.py` (phase 06) |
| Reciprocal rank fusion (k = 60) | Cormack et al. 2009 | `query/fuse.py` (phase 02, 07) |
| Aggregates fail under retrieval | TimelineQA | eval arms A1 vs A4 (phase 09) |
| Verifiable deletion | SQLite `secure_delete`, FTS5 notes | `memory/forget.py` (phase 06) |
| Sleep-time consolidation | Letta, LangMem | `memory/consolidate.py` (phase 06) |

## 1. Stack (proposed)
| Concern | Choice | Fallback |
|---|---|---|
| Runtime | Python 3.12, uv, `src/` layout | — |
| DB | SQLite via `sqlcipher3-wheels` (SQLCipher 4); spike S1 gates it (ADR 0005) | stdlib `sqlite3` + disk encryption |
| DB access | plain SQL in `sql/`, thin Python wrapper, no ORM (ADR 0004) | — |
| Key store | `keyring` (Windows Credential Manager) + one-time recovery code (ADR 0005) | — |
| Vectors | sqlite-vec `vec0` (brute force) | NumPy over candidates |
| Full text | Archived (ADR 0025): FTS over photo text removed | — |
| Embeddings | EmbeddingGemma 2 (text + vision, 768-d) via sentence-transformers; spike S2 gates it (ADR 0009) | SigLIP 2 base |
| Faces | OpenCV Zoo YuNet (detect) + SFace (embed) | — |
| OCR | Archived (ADR 0025) | — |
| ID checks | Archived (ADR 0025) | — |
| Images | Pillow + pillow-heif (pinned) | — |
| Places | GeoNames dump + OSM POI extract, `scipy.spatial.cKDTree` | `reverse_geocoder` |
| Time parsing | own rules + `dateparser` + static festival table (ADR 0014) | — |
| Slot matching | RapidFuzz (ADR 0014) | — |
| Config / CLI | pydantic-settings (`PP_` prefix), typer | — |
| UI | FastAPI + Jinja2 + HTMX on `127.0.0.1`, plus a floating hotkey launcher; libraries from spike S6 (ADR 0015) | NiceGUI |
| Tests | pytest, Hypothesis, syrupy; own metric code (ADR 0016) | — |
| Query tracing | `query_log` table (ADR 0014) | — |
| Later (phase 10) | LangGraph, Ollama planner | — |

Framework choices beyond this table are open. Each layer is discussed in a grill session.

## 2. System overview
Six layers write to one database. A layer reads only from layers below it. One exception: user corrections flow downward as constraints.

```
            UI (HTMX)          Launcher (hotkey)
                  \                /
                   MemoryService (read API)
                          |
              Query pipeline (rules → fixed SQL → templates)
                          |
   L4 Profile + procedural | L3 Facts | L2 Episodes | L1 Entities | L0 Observations
                          |
              One SQLCipher file: tables + vec0 + FTS5
                          ^
   Ingestion (scanner, jobs, workers) → Perception (pure functions)
```
The memory is also a graph held in plain tables: nodes are entities, episodes, and photos; edges are facts, `episode_people`, `episode_photos`, and `lineage`. Graph search is SQL in `query/`. There is no graph database (ADR 0012).

## 3. Module boundaries and dependency direction
Arrows mean "may import".
`cli, api, launcher → memory.service → query → memory → perception, db`
`ingest → perception, db`  ·  `security` is used by all layers.
- `perception/` has no DB access. Its functions take bytes and parameters, and return typed values.
- `db/` owns the connection, migrations, and the single Writer.
- `memory/` owns all derivations. Only `memory/` writes L1–L4 tables.
- `query/` reads only. It never calls a generative model unless the planner flag is on.
- `api/` and `launcher/` contain no business logic. They call `MemoryService`.
- `db/` is the only place that opens the database. SQL lives in `sql/`, never inline in Python (ADR 0004).

## 4. Data model
### 4.1 Memory layers
| Layer | Tables | Written by | Trust tier |
|---|---|---|---|
| L0 Observations | `photos`, `files`, `faces`, `place_candidates`, `vec_*` | perception workers | `deterministic` / `model` |
| L1 Entities | `entities`, `persons`, `places`, aliases, exemplars | clustering, POI match, user | `model` / `user` |
| L2 Episodic | `episodes`, `episode_photos`, `episode_people`, `trips` | segmenter | `deterministic` |
| L3 Semantic | `facts` (evidence in `lineage`; the predicate registry is code, `memory/predicates.py`), `deletions` (tombstones) | consolidation rules, user statements | `deterministic` / `user` |
| L4 Profile | no table: a SQL view over confirmed facts (home, work, self) (ADR 0013) | — | — |
| Working | `sessions` | query pipeline | ephemeral |
| Cross-cutting | `derivations`, `lineage`, `corrections`, `deletions` (keyed-HMAC tombstones), `review_items`, `audit_log`, `query_log`, `schema_migrations`, `jobs`, `settings` | everything | — |

### 4.2 Rules
- Every derivation is one `derivations` row (process, version, params, `input_hash`). Each output row stores its `derivation_id`. `lineage` links outputs to inputs, for L1–L4 outputs only. L0 rows carry `(content_hash, stage, model_id)` and a `derivation_id` instead (ADR 0013).
- L0 rows are pure functions of (file bytes, `model_id`, params). Re-running a stage with the same `model_id` writes zero rows. A new `model_id` writes new rows beside the old ones (ADR 0007).
- **Firewall:** no derivation reads `llm_generated` rows or recalled chat content. Every extractor SQL has `WHERE trust_tier IN ('user','deterministic','model')`. `llm_generated` rows exist only from phase 10.
- Corrections point to stable L0 keys (a face is `(content_hash, face_index)`). Persons the owner creates are `user` rows that a rebuild never drops (ADR 0013).
- Facts are never updated in place. Exception: `upsert_fact` sets `support_count` to the larger of the old and the new total (every fact step recomputes its full evidence) and extends `valid_to` for a live row with the same `fact_key` (ADR 0019).
- Every derived table can be rebuilt from L0 plus `corrections`. A migration of a derived table = drop, rebuild, replay corrections.
- Model swap = build a new `vec_*` table in the background, then flip `settings.active_embedding_model`.

### 4.3 Vector tables
`vec_img_eg2_768` (budget 280), `vec_txt_fact` (template text of facts, masked; built in phase 07 with its reader, ADR 0019), `vec_face_sface`. Vectors are L2-normalised. Do not mix budgets in one table. vec0 metadata columns: max 16, no NULL values, no `LIKE`.

## 5. Storage
- Encryption (ADR 0005): plan **A** `sqlcipher3-wheels` + `sqlite_vec.load`. Only fallback **C** (stdlib sqlite + disk encryption). Plan B is dropped. Spike S1 decides.
- Key: a random 256-bit key held by `keyring` (Windows Credential Manager). `pp init` shows a recovery code once; it is never stored.
- File: `%LOCALAPPDATA%\PixelPal\pixelpal.db` (`PP_DB_PATH`). `pp backup` writes a snapshot with the SQLite backup API and keeps the last 3.
- Pragmas: `journal_mode=WAL`, `foreign_keys=ON`, `secure_delete=ON`, `busy_timeout=5000`; FTS5 `secure-delete` on.
- One writer thread serialises writes through a queue. Readers open their own connections. SQL access is plain SQL in `sql/` with no ORM (ADR 0004).
- `schema_migrations(version, name, applied_at_utc, checksum)`. Forward-only files `sql/schema/NNNN_*.sql`, never edited after applied. A derived-table migration = drop, rebuild, replay corrections.
- Photo identity: SHA-256 of file bytes (`content_hash`). Time is UTC ISO 8601 text (ADR 0006).
- KNN is brute force. 100k × ≤1024-d is under 75 ms on the library author's M1 benchmark. No ANN index in the MVP.
- Public reference data (POI, GeoNames) lives in a separate read-only attached file. It needs no encryption.
- Open risks: sqlite-vec inside SQLCipher **[unverified]**; WAL frame encryption **[unverified]**; `secure_delete` does not scrub vec0 or FTS shadow tables (assume so; `VACUUM` after hard delete, then scan the DB, `-wal`, and `-shm` for the canary); `unicode61` on Devanagari splits words at vowel signs: whole-word and prefix queries match, inner parts do not; `trigram` matches parts of 3 or more characters (measured, `tests/unit/test_fts.py`); the 75 ms KNN figure must be measured on Windows.

## 6. Perception algorithms
- **Embedder:** `SentenceTransformer("google/embeddinggemma-2", config_kwargs={"audio_config": None})`. bf16 if supported, else fp32. **Never fp16** (silent NaN). Query prefix `task: search result | query: {q}`; document prefix `title: none | text: {content}`; images take no prefix. Throughput **[unverified]**; spike S2 gates it (ADR 0009). One model at a time on the 4 GB GPU; query embeddings run on CPU (ADRs 0007, 0014).
- **Time resolution order per photo (ADR 0008):** (1) `DateTimeOriginal` + `OffsetTimeOriginal`; (2) naive time + offset from GPS UTC; (3) naive time in home timezone (`Asia/Kolkata`); (4) filename patterns (`IMG-YYYYMMDD-WA####`, `IMG_YYYYMMDD_HHMMSS`, `Screenshot_…`); (5) file mtime. Store `time_source` and confidence. WhatsApp-name dates have confidence ≤ 0.4.
- **Faces:** YuNet at score ≥ 0.7, align on 5 landmarks, SFace embed, L2-normalise. Face quality comes from the YuNet score and the face size only (formula and 0.5 threshold in config). Faces under about 40 px stay as observations but skip clustering (*start value*). SFace dimension is 128 (measured, task 3.1); cosine threshold **[unverified]**; calibrate on about 200 labelled faces.
- **OCR and document detection:** archived, see ADR 0025.
- **Places** (ADR 0018): POI table from an OSM extract (cafe, restaurant, park, gym, hotel…). Query POIs within 100 m, score `exp(-d/40m)` (*start value*). OSM coverage of cafes in Indian cities **[unknown]**; zero-shot scene labels back it up.
- **Captions** are not in the MVP (phase 10). They will be `llm_generated`.

## 7. Memory builder
### 7.1 Faces → people
Mode `You-test` (ADR 0011). `assign_new_faces`: for each ML face with quality ≥ 0.5: KNN `k = min_faces` (3); labelled neighbours within `max_dist` and not in `face_not_person`; score candidate persons by max cosine to their exemplars (up to 20 diverse faces); assign best, `assign_conf = best − second`; else if core point, create a hidden person until 3 faces; else defer. The consolidation pass (§7.5) retries deferred faces, refreshes exemplars (farthest-point sampling), and proposes merges to the review queue (`review_items`). **Never auto-merge.** `assign_source='user'` faces are never unassigned by a re-cluster. Self = largest cluster or selfie person, confirmed once by the user.

### 7.2 Episodes
Mode `You-test` (ADR 0011). Only camera photos form episodes: EXIF camera make or model present, and `time_source` is one of the first three steps of ADR 0008. Screenshots and WhatsApp images stay searchable but outside episodes. `segment(photos, …)` in six steps, built in this order: steps 1–4 first; step 5 only if F1 ≥ 0.85 fails without it; step 6 (trips) goes to the phase 05 grill. (1) camera-source photos sorted by UTC time, gaps floored at 1 s; (2) PhotoTOC rule `log g_N ≥ log 17 + mean(log g over ±10)`, never split under 5 min, always split over 6 h; (3) split on a jump over 1.5 km between geotagged photos; (4) merge adjacent same-place segments under 2 h apart; (5) content sub-split for segments over 23 photos and 3 h when mean-embedding cosine distance > 0.35; (6) group into trips when over 75 km from home and within 2 days. All numbers are *start values*.
Each consolidation re-segments all camera photos (cheap: one sort). An incremental tail version is built only if a measurement shows the full run is slow. Episode ids stay stable when photo-set Jaccard ≥ 0.5. Titles are templates, not LLM text.

### 7.3 Entities
Places, home, and trips: ADR 0018. Home = DBSCAN cluster (about 200 m) with most distinct local nights (20:00–05:00), ≥ 5 days; it is a proposal the owner confirms. Work is dropped from the MVP. Document entities are keyed by `number_hmac`.

### 7.4 Facts (bi-temporal)
Mode `You-test` (ADR 0013). Two timelines per fact: world time (`valid_from`, `valid_to`) and record time (`recorded_at`, `expired_at`). A predicate registry replaces any LLM judge. Queries and the UI read "current" only; an "as known at" read exists in the Python API and `pp explain`.

| Predicate | Cardinality | Gate |
|---|---|---|
| `companion_of` | many | ≥ 3 episodes on ≥ 2 days |
| `visits` | many | ≥ 2 episodes at place |
| `home_area` | one | night rule, ≥ 5 days, owner confirmed (ADR 0018) |
| `lives_in`, `relation_to_self` | one | user statements only |

`routine` is dropped: no MVP question needs it (ADR 0013).

`fact_key` = truncated SHA-256 of `subj|pred|obj|day-bucket(valid_from)`. For `one` predicates, a new fact with a different object closes the older one (`valid_to = new.valid_from`, `expired_at = now`, `superseded_by`). Quality gate before commit: predicate in registry, entities exist, support met, confidence ≥ 0.5. "Current" = `expired_at IS NULL AND (valid_to IS NULL OR valid_to > :t)`. Multi-hop questions use a recursive CTE capped at depth 3.

### 7.5 Consolidation
Runs at the end of `pp index` and with `pp consolidate`. No scheduler, no idle or power detection in the MVP (ADRs 0010, 0011). Steps: (1) one atomic step: assign faces, refresh exemplars, re-segment all camera photos, rebuild places, propose home, group trips, queue review items; (2) one step per fact family (`facts_documents`, `facts_episodes`), each in its own transaction and recorded as one `derivations` row keyed by its input. The run stops at the first failed step; earlier steps stay, and the next run starts from the top (ADR 0019). `vec_txt_fact` waits for phase 07. Optional LLM text is phase 10.

### 7.6 Provenance
`explain(kind, id)` walks `lineage` (L1–L4 rows) down to photo hashes and returns a tree (process, version, model, confidence, trust tier). Every answer stores a `provenance_id` listing the episode, fact, and photo ids it used. Metrics: coverage and precision.

### 7.7 Corrections (replayable rows)
`assign_face`, `not_this_person`, `merge_person` (tombstone via `merged_into`), `split_person`, `rename`, `add_alias`, `set_place`, `confirm_fact`, `reject_fact`. The `corrections` table is append-only; undo is a new row. Corrections point to stable L0 keys. After any full re-derivation, replay corrections in id order. A rejected fact key is blocked from re-derivation.

### 7.8 Deletion
Two modes (ADR 0013): **retract** (bi-temporal close) and **hard forget** on a photo or person. "Decay" is dropped. Hard forget runs as one transaction: (1) closure over `lineage`; (2) delete leaf rows (vec0 by rowid, FTS via triggers, faces, text, detections, evidence); (3) re-derive dependents; (4) write a `deletions` row with keyed HMACs only, as tombstones that block re-ingest (a forgotten person adds `(content_hash, 'faces')` tombstones and keeps the photos); (5) `VACUUM`, `wal_checkpoint(TRUNCATE)`, delete thumbnails and crops; (6) verify with a sweep over `sqlite_master` including shadow tables, the `-wal` and `-shm` files, and a canary string. Backups count as incomplete deletion until they rotate: `pp backup` keeps 3 snapshots, and a hard forget prints a warning that lists older ones.

### 7.9 Profile and working memory
Profile is a SQL view over confirmed facts. `profile_facts`, `user_rules`, and `learned_prefs` are removed from the MVP; rules and learned preferences go to phase 10 (ADR 0013). `sessions` hold the last slots and result ids only; 30-minute slot TTL; purge after 7 days (*start values*; ADR 0014). Nothing moves from working to long-term memory except by explicit confirmation.

## 8. Query pipeline
Stages are plain functions `state -> partial dict` run by a small runner. They can later drop into a LangGraph `StateGraph` unchanged.
1. **Normalize:** NFKC, lowercase, strip possessives, map common Hinglish function words. English and Hinglish in Latin script only; Devanagari query input waits for a golden test that shows a need (ADR 0014).
2. **TemporalResolver:** `resolve(text, now, home_tz) -> [start, end) | None`. Regex and gazetteer first; `dateparser.search_dates` fallback with `PREFER_DATES_FROM=past`, `DATE_ORDER=DMY`, `RETURN_TIME_SPAN=True`. Festivals from a static table file made once offline, ±2 days (no `holidays` library). dateparser behaviour on "last weekend" and "on Monday" **[unverified]**.
3. **Intent:** hard regex rules → nearest centroid over 15–20 prototypes per intent (embedded with a manual `task: classification | query:` prefix) → fall back to `find_photos` when score or margin is low. Thresholds come from a 50 + 50 template calibration set plus 20 queries the owner writes. The query embedding runs on CPU in the `pp serve` process.
4. **Slots:** RapidFuzz 1–3-grams against per-user gazetteers; cutoff ≥ 90 for names ≤ 4 chars, else ≥ 85; token boundaries required. Leftover words go to vector retrieval.
5. **Session inheritance:** a query with a slot but no intent inherits the previous intent within 30 min.
6. **Plan and execute:** one versioned SQL file per intent in `sql/queries/`. Intents: `who_with`, `last_seen_person`, `count_events`, `where_was_i`, `find_photos`, `timeline`, `about_entity` (neighbourhood of an entity, depth ≤ 2), `out_of_scope`. Fact search over `vec_txt_fact` is the fallback for questions that match no intent, before `out_of_scope` (ADRs 0012, 0014). `find_photos` = hard filters → image vec → weighted RRF (k = 60) → MMR across episodes.
7. **Render:** `render(intent, rows, slots) -> Answer(text, photo_ids, chips, provenance_id)` from templates. Chips echo the parse and are removable; a tap removes that slot for this query only. A lasting change is an explicit correction (`add_alias`, `set_place`). Ask only when two candidates are within 5 fuzzy points, when the margin is low, or when the weekday has no photos but a neighbour has. Never block when results exist.
8. **Log:** one `query_log` row per query with per-stage timings.
Optional planner (phase 10): `QueryPlan` schema enforced through Ollama structured output at `temperature=0`, 1.5 s timeout. Every field is re-resolved by the same gazetteer and resolver. The LLM never writes SQL.

## 9. API contract (local UI)
FastAPI on `127.0.0.1:8000` (config; fails if busy). `pp serve` opens the browser with a one-time token; the server sets an HttpOnly, SameSite=Strict cookie and redirects. Only `Host: 127.0.0.1:<port>` is accepted. Every POST needs a CSRF header. The launcher and the browser load the same HTML. Full rules: ADR 0015.
| Route | Purpose |
|---|---|
| `GET /`, `GET /search?q=` | answer card, chips, photo grid |
| `GET /thumb/{photo_id}?s=256`, `GET /full/{photo_id}` | by ID only; ETag = content hash; thumbs are DB blobs made without EXIF; `/full` streams the original to the local UI |
| `GET /people`, `POST /faces/{id}/assign`, `POST /people/merge`, `POST /people/{id}/split`, `POST /faces/{id}/not` | corrections |
| `GET /review` | review queue |
| `GET /why/{provenance_id}` | provenance tree |
| `POST /forget` | hard forget: dry-run count, typed confirmation, then sweep report and backup warning |
| `GET /jobs` | stage and status counts |
Never mount `StaticFiles` on the photo root. No Telegram and no MCP in the MVP (ADR 0015). The floating launcher calls the same routes. `audit_log` records forgets. Full interface rules: ADR 0015.

## 10. Ingestion and jobs
All rules: ADR 0010.
- Discovery: no file watcher in the MVP. `pp index` scans the configured folders. A path is processed when size and mtime are stable for 8 s. Ignore Syncthing temp files. Source folders are read-only: PixelPal never writes, moves, or deletes there. Types: JPEG, HEIC, PNG, WebP.
- Identity: photos keyed by `content_hash`; `files` maps paths to hashes. Same hash at a new path = update `files`. An edited file is a new photo. A missing file is marked `missing`; only the owner's forget command deletes.
- Stages: `exif → thumb → embed_img → faces → places`. `places` is an empty slot until phase 05. Each is a `jobs` row keyed `(content_hash, stage, model_id)` with status `pending`, `running`, `done`, `failed`. Rows stuck in `running` over 10 min reset. Permanent failure after 3 attempts. Errors store type and stage only.
- Worker loop: one worker goes stage by stage over all pending photos, loads a model once, takes batches of 32, writes one Writer transaction per batch, then unloads. Async I/O for files; blocking model calls in worker threads.
- Logs: JSON, `content_hash` and stage only, never paths or file names. `pp index` shows progress per stage.
- Sync from phone: Syncthing-Fork one-way send-only, or `adb pull` in development.
- `pp doctor` checks: extension loading, `vec_version()`, SQLite ≥ 3.41, FTS5 + trigram, `cipher_status`, CUDA/bf16 flags, pillow-heif version, model file hashes, source folders readable, free disk space.

## 11. Security model
- DB encrypted; key in OS keyring. Key loss: one-time recovery code and `pp backup` (ADR 0005). Rules: ADR 0001.
- Egress (any future channel, any cloud LLM) is off. The MVP has no egress channel (ADR 0015).
- Untrusted content (filenames, chat text) is data, never instructions.
- Photo serving by ID only. Path-traversal fuzz test on `/thumb` returns only 404.

## 12. Observability
`query_log` (per-stage timings, parse, chosen intent, corrections). No OpenTelemetry or Phoenix in the MVP (ADR 0014). Structured JSON logging. Provenance coverage and precision are tracked metrics.

## 13. Test strategy
- Unit and property tests (Hypothesis) for time, segmentation, fact closure.
- Snapshot tests (syrupy) for 100 canonical query plans.
- Deletion tests: tombstone sweep and canary.
- Integration tests for jobs, crash and restart, idempotency.
- Golden tests for dateparser table, cross-platform answers (phase 11).
- Unit tests use no network, GPU, or Docker, and finish in under 10 s.
- Interface tests: every route through the FastAPI test client; path-traversal fuzz on `/thumb` and `/full`; token, Host header, and CSRF tests (ADR 0015).

## 14. Eval method
Full rules: ADR 0016. Layers are tested apart. A seeded **synthetic gallery generator** (`eval/generator/`) builds a persona timeline and injects L0 observations (noisy EXIF, GPS, face vectors) with `ground_truth.jsonl`; no images and no models. Perception models are tested on their own sets (the owner's private labelled faces). A small end-to-end run (500–1k photos) uses real synthetic images. QA is template-generated in seven categories: who-with, when-last, aggregate count, temporal order, knowledge update, abstention, `about_entity`. Split by persona or month, never at random. A private real set (100–300 questions, hashed photo ids) stays git-ignored; only aggregates are committed. The generator grows with each phase.
Arms: A0 metadata SQL · A1 image vectors · A2 + OCR/FTS (archived, ADR 0025) · A3 + faces · A4 + episodes · A5 full memory. B1/B2 LLM baselines are phase 10. Hypotheses are written before any run: faces drive who-with, episodes plus SQL drive aggregates. At least 100 questions per category; report arm differences with a 95% bootstrap interval. Scale runs (10k, 50k, 100k) use injected observations and random unit vectors.
CI tiers: (1) every push, < 2 min: lint, types, unit + property; (2) every PR, < 10 min: 500-photo smoke eval on injected observations, with gates; (3) full eval, local; (4) private set, local only. Metric code is our own. Results: versioned JSON (git sha, seed, model hashes, metrics) plus `run.jsonl` per arm. Reports go to `docs/eval-reports/`.
Metrics per layer: faces (BCubed, merge rate), episodes (Boundary F1, Boundary Similarity), places, retrieval (recall@k, MRR, nDCG), QA (exact/Jaccard, abstention), memory quality (junk rate, provenance), systems (p50/p95, photos/s, bytes per photo).

## 15. Latency budget
Structured intents p95 < 500 ms warm including one query embedding. Vector KNN p95 < 150 ms on 100k rows. The query embedding runs on CPU. First-index time for 10k photos: overnight (measure in spike S2).

## 16. Repo layout (proposed)
```
pyproject.toml  uv.lock  .env.example  README.md  LICENSE
sql/schema/NNNN_*.sql   sql/queries/*.sql      # shared verbatim with a future Android port
src/pixelpal/
  config.py  cli.py
  db/ connection.py migrate.py writer.py scrub.py
  perception/ types.py exif_time.py thumbs.py embedder.py faces.py places.py
  ingest/ scanner.py hashing.py jobs.py workers.py
  memory/ service.py provenance.py faces_assign.py people.py places_fuse.py episodes.py predicates.py facts.py consolidate.py corrections.py forget.py working.py
  query/ pipeline.py normalize.py temporal.py festivals.py intents.py slots.py plans.py execute.py fuse.py templates.py clarify.py
  security/ keys.py redact.py audit.py
  api/ app.py routes/ templates/ static/
  launcher/ app.py     obs/ query_log.py
tools/ build_poi.py build_geonames.py build_festivals.py
eval/ generator/ questions/ harness.py metrics/ arms/ results/ private/
tests/ unit/ property/ snapshots/ integration/ deletion/ fixtures/
```
CLI `pp`: `init scan index consolidate ask serve launcher backup explain eval doctor`.

## 17. Android path (phase 11)
Reuse SQL files and schema, not Python. Kotlin + Compose. LiteRT-LM embedder, SQLCipher for Android with sqlite-vec (custom build, unproven) or requery SQLite + loadable sqlite-vec, WorkManager for jobs, MediaStore `getGeneration()` for scanning. Portability test: same synthetic DB and same 100 queries give identical answers in Python and Kotlin. Cross-runtime embedding cosine ≥ 0.99 on a 500-image probe (*start value*).

## 18. Risks
1. SQLCipher with sqlite-vec on Windows **[unverified]**: decides the single-file design.
2. SFace threshold **[unverified]**: a wrong value raises the merge rate.
3. Archived (ADR 0025).
4. EmbeddingGemma 2 throughput and license link **[unverified]**.
5. Licenses unconfirmed: GeoNames, SQLCipher wheels. (DigiFace is no longer used; ADR 0016.)
6. Key loss means data loss. Mitigation: recovery code shown once, `pp backup` with 3 snapshots (ADR 0005). The owner must save the code.
7. dateparser on "last weekend", "on Monday", bare months **[unverified]**.
8. Plan size: about 20 weeks at 15–20 h/week.
9. Archived (ADR 0025).
10. Floating launcher libraries and hotkey behaviour on Windows **[unverified]**: spike S6 (ADR 0015).

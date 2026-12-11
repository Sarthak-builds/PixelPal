# PixelPal — Architecture

Source: research report (Dec 2026), kept in the owner's files. **All choices are proposed.** A choice becomes final when an ADR records it. Items marked **[unverified]** need a spike. Parameters marked *start value* are engineering guesses to tune.
Reasons for choices go to `adr/`. Acceptance criteria go to `feature-specs/`. UI goes to `design.md`.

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
| DB | SQLite via `sqlcipher3-wheels` (SQLCipher 4) | stdlib `sqlite3` + disk encryption + AES-GCM sensitive tier |
| Vectors | sqlite-vec `vec0` (brute force) | NumPy over candidates |
| Full text | FTS5 (`unicode61` + `trigram`) | — |
| Embeddings | EmbeddingGemma 2 (text + vision, 768-d) via sentence-transformers | SigLIP 2 base |
| Faces | OpenCV Zoo YuNet (detect) + SFace (embed) | — |
| OCR | PaddleOCR PP-OCRv5 mobile | RapidOCR/ONNX, Tesseract, EasyOCR |
| ID checks | python-stdnum (Aadhaar Verhoeff, PAN, VID) | own validators |
| Images | Pillow + pillow-heif (pinned) | — |
| Places | GeoNames dump + OSM POI extract, `scipy.spatial.cKDTree` | `reverse_geocoder` |
| Time parsing | own rules + `dateparser` + `holidays.India` | — |
| Slot matching | RapidFuzz, `indic-transliteration` | — |
| Config / CLI | pydantic-settings (`PP_` prefix), typer | — |
| UI | FastAPI + Jinja2 + HTMX, bound to `127.0.0.1` | NiceGUI |
| Telegram | python-telegram-bot 22.x, long polling | — |
| MCP | official `mcp` Python SDK v2, stdio | — |
| Tests | pytest, Hypothesis, syrupy, segeval, scikit-learn | — |
| Dev tracing | `query_log` table + OpenTelemetry → Arize Phoenix | — |
| Later (phase 10) | LangGraph, Ollama planner | — |

Framework choices beyond this table are open. Each layer is discussed in a grill session.

## 2. System overview
Six layers write to one database. A layer reads only from layers below it. One exception: user corrections flow downward as constraints.

```
            UI (HTMX)   Telegram   MCP
                  \        |        /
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

## 3. Module boundaries and dependency direction
Arrows mean "may import".
`cli, api, bots, mcp → memory.service → query → memory → perception, db`
`ingest → perception, db`  ·  `security` is used by all layers.
- `perception/` has no DB access. Its functions take bytes and parameters, and return typed values.
- `db/` owns the connection, migrations, and the single Writer.
- `memory/` owns all derivations. Only `memory/` writes L1–L4 tables.
- `query/` reads only. It never calls a generative model unless the planner flag is on.
- `api/`, `bots/`, `mcp/` contain no business logic. They call `MemoryService`.

## 4. Data model
### 4.1 Memory layers
| Layer | Tables | Written by | Trust tier |
|---|---|---|---|
| L0 Observations | `photos`, `files`, `faces`, `photo_text`, `place_candidates`, `doc_detections`, `vec_*`, `fts_*` | perception workers | `deterministic` / `model` |
| L1 Entities | `entities`, `persons`, `places`, `documents`, aliases, exemplars | clustering, POI match, document dedup, user | `model` / `user` |
| L2 Episodic | `episodes`, `episode_photos`, `episode_people`, `trips` | segmenter | `deterministic` |
| L3 Semantic | `facts`, `fact_evidence`, `predicates` | consolidation rules, user statements | `deterministic` / `user` |
| L4 Profile | `profile_facts`, `user_rules`, `learned_prefs` | consolidation, user | `deterministic` / `user` / `llm_generated` |
| Working | `sessions` | query pipeline | ephemeral |
| Cross-cutting | `derivations`, `lineage`, `corrections`, `deletions`, `audit_log`, `query_log`, `schema_migrations`, `jobs`, `settings` | everything | — |

### 4.2 Rules
- Every derivation is one `derivations` row (process, version, params, `input_hash`). Each output row stores its `derivation_id`. `lineage` links outputs to inputs.
- L0 rows are pure functions of (file bytes, `model_id`, params). Re-running a stage with the same `model_id` writes zero rows.
- **Firewall:** no derivation reads `llm_generated` rows or recalled chat content. Every extractor SQL has `WHERE trust_tier IN ('user','deterministic','model')`.
- Facts are never updated in place. Exception: `upsert_fact` increments `support_count` and extends `valid_to` for a live row with the same `fact_key`.
- Every derived table can be rebuilt from L0 plus `corrections`. A migration of a derived table = drop, rebuild, replay corrections.
- Model swap = build a new `vec_*` table in the background, then flip `settings.active_embedding_model`.

### 4.3 Vector tables
`vec_img_eg2_768` (budget 280), `vec_img_eg2_768_hi` (budget 1120, document-like images only), `vec_txt_eg2_768` (masked OCR text), `vec_face_sface`. Vectors are L2-normalised. Do not mix budgets in one table. vec0 metadata columns: max 16, no NULL values, no `LIKE`.

## 5. Storage
- Encryption options: **A** `sqlcipher3-wheels` + `sqlite_vec.load`; **B** custom SQLCipher build with sqlite-vec compiled in; **C** stdlib sqlite + disk encryption + AES-GCM on the sensitive tier. Chosen in spike S1.
- Key from the OS keyring (Windows DPAPI). Library not researched.
- Pragmas: `journal_mode=WAL`, `foreign_keys=ON`, `secure_delete=ON`, `busy_timeout=5000`.
- One writer thread serialises writes through a queue. Readers open their own connections.
- `schema_migrations(version, applied_at, checksum)`. SQL schema in `sql/schema/NNNN_*.sql`.
- KNN is brute force. 100k × ≤1024-d is under 75 ms on the library author's M1 benchmark. No ANN index in the MVP.
- Public reference data (POI, GeoNames) lives in a separate read-only attached file. It needs no encryption.
- Open risks: sqlite-vec inside SQLCipher **[unverified]**; WAL frame encryption **[unverified]**; `secure_delete` does not scrub vec0 or FTS shadow tables (assume so, always `VACUUM` after hard delete); `unicode61` on Devanagari **[untested]**.

## 6. Perception algorithms
- **Embedder:** `SentenceTransformer("google/embeddinggemma-2", config_kwargs={"audio_config": None})`. bf16 if supported, else fp32. **Never fp16** (silent NaN). Query prefix `task: search result | query: {q}`; document prefix `title: none | text: {content}`; images take no prefix. Throughput **[unverified]**.
- **Time resolution order per photo:** (1) `DateTimeOriginal` + `OffsetTimeOriginal`; (2) naive time + offset from GPS UTC; (3) naive time in home timezone (`Asia/Kolkata`); (4) filename patterns (`IMG-YYYYMMDD-WA####`, `IMG_YYYYMMDD_HHMMSS`, `Screenshot_…`); (5) file mtime. Store `time_source` and confidence. WhatsApp-name dates have confidence ≤ 0.4.
- **Faces:** YuNet at score ≥ 0.7, align on 5 landmarks, SFace embed, L2-normalise. Faces under about 40 px stay as observations but skip clustering (*start value*). SFace dimension and cosine threshold **[unverified]**; calibrate on about 200 labelled faces.
- **OCR is gated:** run only on screenshots, document-like images, and photos with detected text boxes. Add the Devanagari recognizer when needed. Kannada and Bengali are not covered by PP-OCRv5. Store OCR text only after masking.
- **Document detection** fuses three signals: regexes (Aadhaar with Verhoeff, masked Aadhaar, VID, PAN, passport MRZ), keyword hits, and zero-shot image similarity. Assign a type when a checksum-valid number exists, or when ≥ 2 keywords match and the zero-shot margin is ≥ 0.05 (*start value*). Replace every ID number with its masked form before any write. Store a keyed HMAC of the number so two photos of one card join one document entity.
- **Places:** POI table from an OSM extract (cafe, restaurant, park, gym, hotel…). Query POIs within 100 m, score `exp(-d/40m)` (*start value*). OSM coverage of cafes in Indian cities **[unknown]**; zero-shot scene labels back it up.
- **Captions** are optional and `llm_generated`.

## 7. Memory builder
### 7.1 Faces → people
`assign_new_faces`: for each ML face with quality ≥ 0.5: KNN `k = min_faces` (3); labelled neighbours within `max_dist` and not in `face_not_person`; score candidate persons by max cosine to their exemplars (up to 20 diverse faces); assign best, `assign_conf = best − second`; else if core point, create a hidden person until 3 faces; else defer. A nightly pass retries deferred faces, refreshes exemplars (farthest-point sampling), and proposes merges to a review queue. **Never auto-merge.** `assign_source='user'` faces are never unassigned by a re-cluster. Self = largest cluster or selfie person, confirmed once by the user.

### 7.2 Episodes
`segment(photos, …)` in six steps: (1) camera-source photos sorted by UTC time, gaps floored at 1 s; (2) PhotoTOC rule `log g_N ≥ log 17 + mean(log g over ±10)`, never split under 5 min, always split over 6 h; (3) split on a jump over 1.5 km between geotagged photos; (4) merge adjacent same-place segments under 2 h apart; (5) content sub-split for segments over 23 photos and 3 h when mean-embedding cosine distance > 0.35; (6) group into trips when over 75 km from home and within 2 days. All numbers are *start values*.
Segmentation is incremental: re-segment only the open tail minus a margin of 10 gaps. Episode ids stay stable when photo-set Jaccard ≥ 0.5. Titles are templates, not LLM text.

### 7.3 Entities
Home = DBSCAN cluster (about 200 m) with most distinct local nights (20:00–05:00). Work = cluster with most distinct weekdays 09:00–18:00. Both need ≥ 5 days. Both are facts that await user confirmation. Document entities are keyed by `number_hmac`.

### 7.4 Facts (bi-temporal)
Two timelines per fact: world time (`valid_from`, `valid_to`) and record time (`recorded_at`, `expired_at`). A predicate registry replaces any LLM judge.

| Predicate | Cardinality | Gate |
|---|---|---|
| `companion_of` | many | ≥ 3 episodes on ≥ 2 days |
| `visits` | many | ≥ 2 episodes at place |
| `home_area`, `work_place` | one | night / weekday rule, ≥ 5 days |
| `holds_aadhaar`, `holds_pan`, `holds_passport`, `holds_dl` | one | checksum-valid or ≥ 0.9 confidence |
| `lives_in`, `relation_to_self` | one | user statements only |
| `routine` | many | ≥ 3 weeks same (place category, weekday, hour band) |

`fact_key = sha1(subj|pred|obj|day-bucket(valid_from))`. For `one` predicates, a new fact with a different object closes the older one (`valid_to = new.valid_from`, `expired_at = now`, `superseded_by`). Quality gate before commit: predicate in registry, entities exist, support met, confidence ≥ 0.5. "Current" = `expired_at IS NULL AND (valid_to IS NULL OR valid_to > :t)`. Multi-hop questions use a recursive CTE capped at depth 3.

### 7.5 Consolidation
Runs after 30 min idle with ≥ 200 new photos, and nightly on AC power (*start values*). Eight steps, each one derivation run: assign faces; re-segment tail; refresh episode data; recompute facts and closure; recompute home/work; recompute profile; regenerate optional LLM text only if `input_hash` changed; push low-margin items to the review queue.

### 7.6 Provenance
`explain(kind, id)` walks `lineage` to `photos` and returns a tree (process, version, model, confidence, trust tier). Every answer stores a `provenance_id` listing the episode, fact, and photo ids it used. Metrics: coverage and precision.

### 7.7 Corrections (replayable rows)
`assign_face`, `not_this_person`, `merge_person` (tombstone via `merged_into`), `split_person`, `rename`, `add_alias`, `set_place`, `confirm_fact`, `reject_fact`. After any full re-derivation, replay corrections in id order. A rejected fact key is blocked from re-derivation.

### 7.8 Deletion
Modes: **decay** (default, ranking only), **retract** (bi-temporal close), **hard forget** (one transaction): (1) closure over `lineage`; (2) delete leaf rows (vec0 by rowid, FTS via triggers, faces, text, detections, evidence); (3) re-derive dependents; (4) write a `deletions` row with a hash only; (5) `VACUUM`, `wal_checkpoint(TRUNCATE)`, delete thumbnails and crops; (6) verify with a sweep over `sqlite_master` including shadow tables and a canary string. Backups count as incomplete deletion until they rotate.

### 7.9 Profile, procedural, working memory
`profile_facts` hold deterministic aggregates rendered by templates. `user_rules` and `learned_prefs` hold explicit rules and confirmed interpretations; each row keeps `source_query_id` and can be revoked. `sessions` hold the last slots and results; 30-minute slot TTL; purge after 7 days (*start values*). Nothing moves from working to long-term memory except by explicit confirmation.

## 8. Query pipeline
Stages are plain functions `state -> partial dict` run by a small runner. They can later drop into a LangGraph `StateGraph` unchanged.
1. **Normalize:** NFKC, lowercase, transliterate Devanagari, strip possessives, map Hinglish function words.
2. **TemporalResolver:** `resolve(text, now, home_tz) -> [start, end) | None`. Regex and gazetteer first; `dateparser.search_dates` fallback with `PREFER_DATES_FROM=past`, `DATE_ORDER=DMY`, `RETURN_TIME_SPAN=True`. Festivals from a precomputed table, ±2 days. dateparser behaviour on "last weekend" and "on Monday" **[unverified]**.
3. **Intent:** hard regex rules → nearest centroid over 15–20 prototypes per intent (embedded with a manual `task: classification | query:` prefix) → fall back to `find_photos` when score or margin is low. Thresholds come from a 50 + 50 calibration set.
4. **Slots:** RapidFuzz 1–3-grams against per-user gazetteers; cutoff ≥ 90 for names ≤ 4 chars, else ≥ 85; token boundaries required. Leftover words go to vector and FTS retrieval.
5. **Session inheritance:** a query with a slot but no intent inherits the previous intent within 30 min.
6. **Plan and execute:** one versioned SQL file per intent in `sql/queries/`. Intents: `who_with`, `find_document`, `last_seen_person`, `count_events`, `where_was_i`, `find_photos`, `timeline`, `out_of_scope`. `find_photos` = hard filters → FTS5 + image vec + text vec → weighted RRF (k = 60) → MMR across episodes.
7. **Render:** `render(intent, rows, slots) -> Answer(text, photo_ids, chips, provenance_id)` from templates. Chips echo the parse and are removable; a tap becomes a `learned_prefs` label. Ask only when two candidates are within 5 fuzzy points, when the margin is low, or when the weekday has no photos but a neighbour has. Never block when results exist.
8. **Log:** one `query_log` row per query with per-stage timings.
Optional planner (phase 10): `QueryPlan` schema enforced through Ollama structured output at `temperature=0`, 1.5 s timeout. Every field is re-resolved by the same gazetteer and resolver. The LLM never writes SQL.

## 9. API contract (local UI)
FastAPI on `127.0.0.1` with a random per-launch session token.
| Route | Purpose |
|---|---|
| `GET /`, `GET /search?q=` | answer card, chips, photo grid |
| `GET /thumb/{photo_id}?s=256`, `GET /full/{photo_id}` | by ID only; ETag = content hash; GPS stripped from thumbs; sensitive photos blurred without reveal token |
| `GET /people`, `POST /faces/{id}/assign`, `POST /people/merge`, `POST /people/{id}/split`, `POST /faces/{id}/not` | corrections |
| `GET /review` | review queue |
| `GET /why/{provenance_id}` | provenance tree |
| `POST /reveal` | PIN → 5-minute in-memory token; backoff and lockout; audit row |
| `POST /forget` | hard forget with confirmation and report |
| `GET /jobs` | stage and status counts |
Never mount `StaticFiles` on the photo root. Telegram: opt-in, long polling, owner ID allowlist, masked text only, no document images, `callback_data` holds opaque keys. MCP over stdio, read-only by default: `search_memory`, `get_photo` (thumbnail only), `explain`, `list_people`, `timeline`. Write tools behind a config flag, off by default. Every MCP and Telegram call goes to `audit_log`.

## 10. Ingestion and jobs
- Discovery: `watchdog` events feed a debounced set. A path is processed when size and mtime are stable for 8 s. Full rescan at start and every 6 h. Ignore Syncthing temp files.
- Identity: photos keyed by `content_hash`; `files` maps paths to hashes.
- Stages: `exif → thumb → embed_img → faces → ocr(gated) → docs → places → embed_txt → index_fts`. Each is a `jobs` row keyed `(content_hash, stage, model_version)`. One worker per model; batch of 32; one transaction through the Writer. Rows stuck in `running` over 10 min reset. Permanent failure after 3 attempts.
- Sync from phone: Syncthing-Fork one-way send-only, or `adb pull` in development.
- `pp doctor` checks: extension loading, `vec_version()`, SQLite ≥ 3.41, FTS5 + trigram, cipher active, CUDA/bf16 flags, pillow-heif version, model file hashes.

## 11. Security model
- DB encrypted; key in OS keyring. Backup and key-loss plan is an open item.
- Raw ID numbers are never stored. Masked text plus keyed HMAC only. A DB-wide regex sweep test must find zero unmasked Verhoeff-valid 12-digit strings.
- Sensitive tier: document OCR text and document thumbnails. PIN reveal (scrypt or Argon2id), audit log.
- Egress (Telegram, MCP, any cloud LLM) gets masked text only.
- Untrusted content (OCR text, filenames, chat text) is data, never instructions.
- Photo serving by ID only. Path-traversal fuzz test on `/thumb` returns only 404.
- Test documents are fake, watermarked SPECIMEN, with invalid checksums.

## 12. Observability
`query_log` (per-stage timings, parse, chosen intent, corrections). Dev only: OpenTelemetry spans to Arize Phoenix on `:6006`. Structured JSON logging. Provenance coverage and precision are tracked metrics.

## 13. Test strategy
- Unit and property tests (Hypothesis) for time, segmentation, fact closure, masking.
- Snapshot tests (syrupy) for 100 canonical query plans.
- Deletion tests: tombstone sweep and canary.
- Integration tests for jobs, crash and restart, idempotency.
- Golden tests for Hindi OCR strings, dateparser table, cross-platform answers (phase 11).
- Unit tests use no network, GPU, or Docker, and finish in under 10 s.

## 14. Eval method
A seeded **synthetic gallery generator** (`eval/generator/`) builds a persona timeline, photos with DigiFace identities, noisy EXIF and GPS, watermarked fake documents, and `ground_truth.jsonl`. QA is template-generated in seven categories: who-with, when-last, document fetch, aggregate count, temporal order, knowledge update, abstention. Split by persona or month, never at random. A private real set (100–300 questions, hashed photo ids) stays git-ignored; only aggregates are committed.
Arms: A0 metadata SQL · A1 image vectors · A2 + OCR/FTS · A3 + faces · A4 + episodes · A5 full memory · B1/B2 optional LLM baselines. Hypotheses are pre-registered: OCR drives documents, faces drive who-with, episodes plus SQL drive aggregates. Runs at 1k, 10k, 50k photos.
CI tiers: (1) unit + property, every push, < 2 min; (2) 500-photo smoke eval with gates, < 10 min; (3) full eval, nightly or manual; (4) private set, local only. Results: versioned JSON (git sha, seed, model hashes, metrics) plus `run.jsonl` per arm. Reports go to `docs/eval-reports/`.
Metrics per layer: faces (BCubed, merge rate), episodes (Boundary F1, Boundary Similarity), places, docs (per-type F1), retrieval (recall@k, MRR, nDCG), QA (exact/Jaccard, abstention), memory quality (junk rate, provenance), systems (p50/p95, photos/s, bytes per photo).

## 15. Latency budget
Structured intents p95 < 500 ms warm including one query embedding. Vector KNN p95 < 150 ms on 100k rows. First-index time for 10k photos: overnight (measure in spike S2).

## 16. Repo layout (proposed)
```
pyproject.toml  uv.lock  .env.example  README.md  LICENSE
sql/schema/NNNN_*.sql   sql/queries/*.sql      # shared verbatim with a future Android port
src/pixelpal/
  config.py  cli.py
  db/ connection.py migrate.py writer.py scrub.py
  perception/ types.py exif_time.py source_classify.py thumbs.py embedder.py faces.py ocr.py id_docs.py masking.py places.py
  ingest/ scanner.py watcher.py hashing.py jobs.py workers.py
  memory/ service.py provenance.py faces_assign.py people.py places_fuse.py episodes.py documents.py predicates.py facts.py consolidate.py corrections.py forget.py profile.py procedural.py working.py
  query/ pipeline.py normalize.py temporal.py festivals.py intents.py slots.py plans.py execute.py fuse.py templates.py clarify.py
  security/ keys.py pin.py redact.py audit.py
  api/ app.py routes/ templates/ static/
  bots/ telegram.py     mcp/ server.py     obs/ query_log.py tracing.py
tools/ build_poi.py build_geonames.py build_festivals.py
eval/ generator/ questions/ harness.py metrics/ arms/ results/ private/
tests/ unit/ property/ snapshots/ integration/ deletion/ fixtures/
```
CLI `pp`: `init scan watch index consolidate ask serve telegram mcp eval doctor`.

## 17. Android path (phase 11)
Reuse SQL files and schema, not Python. Kotlin + Compose. LiteRT-LM embedder, ML Kit OCR (no Tamil or Telugu), SQLCipher for Android with sqlite-vec (custom build, unproven) or requery SQLite + loadable sqlite-vec, WorkManager for jobs, MediaStore `getGeneration()` for scanning. Portability test: same synthetic DB and same 100 queries give identical answers in Python and Kotlin. Cross-runtime embedding cosine ≥ 0.99 on a 500-image probe (*start value*).

## 18. Risks
1. SQLCipher with sqlite-vec on Windows **[unverified]**: decides the single-file design.
2. SFace threshold **[unverified]**: a wrong value raises the merge rate.
3. OCR on photographed Indian ID cards has no benchmark.
4. EmbeddingGemma 2 throughput and license link **[unverified]**.
5. Licenses unconfirmed: PaddleOCR, python-stdnum, DigiFace, GeoNames, SQLCipher wheels.
6. Key loss means data loss. No backup plan yet.
7. dateparser on "last weekend", "on Monday", bare months **[unverified]**.
8. Plan size: about 20 weeks at 15–20 h/week.

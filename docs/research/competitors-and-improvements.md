# PixelPal — Competitors, sources, and improvements

Date: 2026-12-11. Method: web search with summaries of result pages. I did **not** open full pages or PDFs. Each claim below comes from a search summary of the cited URL. Where I could not confirm a claim, it says **not verified**. Where the only source is secondary, it says **secondary**.

## Summary
1. No product found does PixelPal's full set: typed episodes + bi-temporal facts + fixed SQL per intent + sources + local encrypted file. (Not verified for every product; I found no doc that says otherwise.)
2. Google Photos "Ask Photos" is the closest by question type, but it uses cloud Gemini. Apple, Immich, PhotoPrism, Ente, digiKam, Synology cover people, places, dates, and similarity search. I found no doc for count, when-last, or who-with queries in them.
3. Best primary sources exist for: PhotoTOC gaps, RRF, Zep bi-temporal model, Immich clustering, TimelineQA, python-stdnum Aadhaar. These support the design.
4. Weak or missing sources: sqlite-vec inside SQLCipher (no source found), WAL behaviour of `secure_delete` (only a blog), Mem0 issue #4573 (not found), Devanagari FTS5.
5. The riskiest plan items are S1 (SQLCipher + sqlite-vec), SFace threshold, and the hard-forget sweep.
6. Biggest improvements for MVP: use SQLite's own FTS5 `secure-delete` option; skip hash-only storage of ID numbers; add `PRAGMA cipher_status` check to `pp doctor`.
7. Legal point: UIDAI says masked Aadhaar numbers must not be stored outside the Aadhaar Data Vault (2017 FAQ). PixelPal stores masked text. Check this against the current FAQ (v10).

## Competitor table
"Not found" means my search did not find a doc for it. It does not prove the product lacks it.

| Product | People | Places | Time | Documents / ID | Search | Privacy | Deletion | Cannot do (found) |
|---|---|---|---|---|---|---|---|---|
| Google Photos + Ask Photos | Face groups (used by Ask Photos; [Notebookcheck, secondary](https://notebookcheck.net/google-photos-the-ai-search-needs-a-model-of-your-face.1404413.0.html)) | Not found | Natural-language, Gemini | Not found | Gemini Q&A over photos ([blog](https://blog.google/products/photos/ask-photos-google-io-2024/)) | Cloud. Humans may review queries after de-identification ([privacy hub](https://support.google.com/photos/answer/15344015)) | Not found | Cloud only. Not verified: count / when-last accuracy |
| Apple Photos | On-device people, name search ([guide](https://support.apple.com/en-lk/guide/iphone/iph9c7ee918c/15.0/ios)) | Places album + map | Keyword search by date, place | Not found | Keywords; suggestions | On-device recognition ([Apple ML](https://machinelearning.apple.com/research/recognizing-people-photos)) | Not found | Not found: count, when-last, episode query |
| Immich | Faces, modified DBSCAN, incremental ([docs](https://docs.immich.app/features/facial-recognition)) | Location filter ([docs](https://docs.immich.app/features/searching)) | Date range filter | OCR text search since v2.2 ([release](https://immich.app/blog/v2.2.0-release)); no ID-type logic found | CLIP smart search + metadata, Postgres | Self-hosted | Not found | Not found: aggregate, episode, who-with |
| PhotoPrism | Faces; `face:new` filter ([docs](https://docs.photoprism.app/user-guide/organize/people)) | Places viewer, country filter | Calendar, Moments ([features](https://photoprism.app/features)) | Not found | Filters + labels | Self-hosted | Not found | Not found: aggregate, episode |
| Ente | On-device face clusters, user can name and fix ([ML](https://ente.com/ml/)) | Not found | Not found | Not found | On-device CLIP "magic search" ([help](https://help.ente.io/photos/features/search-and-discovery)) | End-to-end encrypted; ML runs on device | Not found | ML not on web app. Not found: aggregate, episode |
| Synology Photos | Face + subject recognition, off by default ([secondary](https://nascompares.com/?p=66952)) | Not found | Not found | Not found | Subject / face albums | NAS-local | Not found | Model-limited hardware (secondary) |
| QNAP | **Not verified** (no source found) | — | — | — | — | — | — | — |
| digiKam | Detect then recognize; user tags first faces ([handbook](https://docs.digikam.org/en/maintenance_tools/maintenance_faces.html)) | Map search ([docs](https://docs.digikam.org/en/main_window/mapsearch_view.html)) | Metadata search | Not found | Rich metadata + tags | Desktop, local | Not found | Not found: aggregate, episode |
| Lifelog research (OmniQuery, LifeGraph, ContextGraph, LifeSeeker) | Varies | Varies | Temporal graphs | Not found | RAG / graph / concept retrieval | OmniQuery code open ([GitHub](https://github.com/ljhnick/omniquery)); others not verified | Not found | Mostly research, LLM-based, not Windows photo galleries. See [LSC review](https://arxiv.org/abs/2506.06743) |
| LifeOS, Menome (knowledge graphs) | — | — | — | Photos not a source (LifeOS) | Source-cited QA (Menome) | Local data (LifeOS); LLM call for synthesis | Not found | Not photo-centric ([search results](https://github.com/nbramia/LifeOS)) |

**Gap reading (my inference, not a source claim):** open products stop at "find photos by filter or look". The sources do not show typed episodes, bi-temporal facts, or verified hard delete in any of them.

## Source notes per topic

### (a) Hybrid search (vectors + FTS + SQL)
- RRF fuses ranked lists without training; the paper says it beats Condorcet and single systems on its tests. [Cormack et al., SIGIR 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf). The `k = 60` value: **not verified** in what I read. Check the paper.
- Immich combines CLIP search with metadata filters (location, faces, date) in Postgres ([docs](https://docs.immich.app/features/searching)). Same pattern as `find_photos`.
- sqlite-vec: vec0 supports up to 16 metadata columns; some types reject `LIKE`, `IS NULL` ([skill mirror, secondary](https://unpkg.com/seekmix@1.3.8/.agents/skills/sqlite-vec/references/tables.md)). Official docs not reached. Matches PixelPal's own note.
- Brute force: benchmark docs say only linear scans are tested; ANN is in alpha releases ([releases](https://github.com/asg017/sqlite-vec/releases)). The "75 ms at 100k × 1024-d on M1" claim: **not verified**; do not rely on it on Windows.

### (b) Incremental face clustering and merge-error control
- Immich: modified DBSCAN; `min faces` is the core-point threshold; clusters kept between runs; searches only a few neighbours for speed ([docs](https://docs.immich.app/features/facial-recognition), [tuning guide](https://docs.immich.app/guides/better-facial-clusters)). Supports PixelPal §7.1 core-point idea.
- Apple: clusters face and upper-body vectors, runs overnight on charger ([Apple ML](https://machinelearning.apple.com/research/recognizing-people-photos)). The "canonical exemplars" detail PixelPal cites: **not verified** in the summary I got.
- Metrics: BCubed and pairwise F are the standard ([Face Clustering, arXiv 1706.05067](https://arxiv.org/pdf/1706.05067)). Supports the BCubed plan.
- Merge-rate control (<1% target): **no primary source found**. The "never auto-merge" rule is PixelPal's own design.
- Patents describe incremental assignment by a classifier ([US11354936](https://patents.google.com/patent/US11354936)). Patent text, not a benchmark.

### (c) Event / episode segmentation
- PhotoTOC: gap is a boundary when it is much longer than a local average of log gaps; falls back to content when times are unreliable ([MS Research](https://www.microsoft.com/en-us/research/?p=155302), [TR-2002-17](https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf)). The exact `log 17` and ±10 window: **not verified** (summary did not show them).
- Cooper et al. 2005: multi-scale temporal similarity, optional content similarity ([ACM TOMM 1(3)](https://api.crossref.org/works/10.1145%2F1083314.1083317), abstract only).
- Place split at 1.5 km, 75 km trips, 23 photos / 3 h: no source found. These are PixelPal start values.

### (d) Bi-temporal facts and provenance
- Zep/Graphiti: two timelines (event time T, ingestion time T'); facts keep validity periods; contradictions invalidate edges ([arXiv 2501.13956](https://arxiv.org/abs/2501.13956v1), [Graphiti](https://github.com/getzep/graphiti)). Supports §7.4. Zep uses an LLM for extraction; PixelPal does not. The paper's scores are the authors' own.
- Mem0 issue #4573 (cited in architecture §0): **not found**. Related: Mem0 blog says writing generated content back to memory makes hallucinations persistent ([Mem0 blog, secondary-by-vendor](https://mem0.ai/blog/memory-poisoning-how-bad-inputs-corrupt-your-ai-agent-s-memory)). Supports the trust firewall idea, not the issue number.
- TimelineQA: template-built synthetic lifelogs; aggregate questions need table-style QA, not plain retrieval ([arXiv 2306.01069](https://arxiv.org/abs/2306.01069)). Supports hypothesis "SQL beats vectors on aggregates". It does not test PixelPal.

### (e) Encrypted SQLite with vector search
- SQLCipher: AES-256 CBC per page; WAL pages encrypted with the DB key (excerpt cut off) ([design](https://www.zetetic.net/sqlcipher/design)). WAL encryption is therefore likely, but **not fully verified**.
- `cipher_status` pragma exists since SQLCipher 4.12.0, to check a handle is encrypted ([changelog](https://sources.debian.org/src/sqlcipher/4.14.0-1/CHANGELOG.md)).
- sqlite-vec loaded into SQLCipher: **no source found**. Loading order (key first, then extension) is my inference. Spike S1 must prove it.
- vec0 shadow tables inside an encrypted file are normal pages, so they should be encrypted (inference; test it).
- Alternatives named in [Turso blog](https://turso.tech/blog/sqlite-encryption-what-developers-actually-use): SEE is paid; SQLite3MultipleCiphers is open.

### (f) Masking ID numbers and safe OCR
- python-stdnum `in_.aadhaar`: 12 digits, Verhoeff check, `^[2-9][0-9]{11}$`, rejects palindromes, `mask()` hides first 8 digits ([docs 2.2](https://arthurdejong.org/python-stdnum/doc/2.2/stdnum.in_.aadhaar), [source](https://sources.debian.org/src/python-stdnum/2.2-1/stdnum/in_/aadhaar.py)). Supports the validator choice.
- VID: last digit is Verhoeff check ([UIDAI circular 46](https://uidai.gov.in/images/46Circular_for_Implementation_of_Virtual_ID_UID_Token_and_Limited_KYC_0001_compressed.pdf)).
- **Legal risk.** UIDAI 2017 FAQ: Aadhaar numbers, "encrypted or masked", must not be stored outside the Aadhaar Data Vault ([FAQ 2017](https://uidai.gov.in/images/resource/FAQs_Aadhaar_Data_Vault_v1_0_13122017.pdf)). Current FAQ v10 ([2025](https://www.uidai.gov.in/images/FAQs_Aadhaar_Data_Vault_03112025_v10.pdf)): I did not read the text. This rule targets entities that use Aadhaar for services; whether it applies to a private person's own gallery: **not verified, legal question**. Ask a lawyer if PixelPal is ever shared.
- PAN format and checksum: **no source found** (PAN has no public checksum; not verified).
- PaddleOCR on photographed Indian ID cards: no benchmark found (matches Risk 3).

### (g) Verified deletion in SQLite
- `secure_delete` zeroes deleted content; default is compile-time, normally off ([sqlite.org pragma](https://www.sqlite.org/pragma.html), via search summary).
- FTS3/FTS5 shadow tables may keep traces even with `secure_delete` (sqlite.org doc page, per summary: [FTS5](https://sqlite.org/fts5.html)).
- FTS5 `secure-delete` option, added in 3.42, removes entries from the index on delete/update ([FTS5 §6.13](https://sqlite.org/fts5.html), [Phoronix, secondary](https://www.phoronix.com/news/SQLite-3.42)). Exact syntax: **not verified**; read §6.13.
- WAL: after a delete, old content can stay in the WAL until a checkpoint truncates it ([antonz.org, secondary](https://antonz.org/sqlite-secure-delete/)). The sqlite.org WAL page ([wal.html](https://www.sqlite.org/wal.html)) explains checkpoint. A sqlite.org line tying them: not found.
- VACUUM + `wal_checkpoint(TRUNCATE)` plan matches these notes. No source tests vec0 shadow tables: **unverified**; the sweep test must cover them.

## What is proven / risky

| Plan item | Status | Basis |
|---|---|---|
| Core-point incremental face clustering | Proven by a shipping product | Immich docs |
| RRF fusion | Proven in IR literature | Cormack 2009 |
| Gap-based event boundaries | Proven in a paper (2002) | PhotoTOC |
| Bi-temporal fact model | Proven as a concept | Zep paper (LLM-based there) |
| SQL beats retrieval on aggregates | Supported in a benchmark; PixelPal must measure | TimelineQA |
| Aadhaar Verhoeff + mask | Proven library | python-stdnum |
| `secure_delete` + VACUUM + checkpoint | Partly proven; WAL link is secondary | sqlite.org, blog |
| FTS5 trigger delete leaves no trace | **Risky**: docs say shadow tables can leak | FTS5 docs |
| sqlite-vec in SQLCipher | **Unverified** | none |
| WAL encrypted by SQLCipher | Likely; excerpt cut | SQLCipher design |
| Merge rate < 1% | **Unverified**; no source | — |
| SFace threshold, 40 px floor | **Unverified** | spike |
| Aadhaar masked storage legal | **Risky** | UIDAI FAQ |
| Episode numbers (1.5 km, 23 photos) | Start values only | — |
| `unicode61` on Devanagari | Untested | — |

## Improvement list

| # | Change | Why | Source | Fit |
|---|---|---|---|---|
| 1 | Turn on FTS5 `secure-delete` option, then still `VACUUM`. Add to `forget.py` and to the sweep. | FTS5 shadow tables can leak despite `secure_delete`. | [FTS5](https://sqlite.org/fts5.html) | MVP-fit |
| 2 | Add `PRAGMA cipher_status` and a "extension loads after key" test to `pp doctor` and spike S1. | Proves encryption is active; fills the main unverified risk. | [SQLCipher changelog](https://sources.debian.org/src/sqlcipher/4.14.0-1/CHANGELOG.md) | MVP-fit |
| 3 | Add a plaintext scan of the on-disk DB, WAL, and temp files for a canary, after hard forget. Already planned; add `-wal` and `-shm` files explicitly. | Old pages persist in WAL until truncate. | [antonz.org (secondary)](https://antonz.org/sqlite-secure-delete/) | MVP-fit |
| 4 | Decide: store masked Aadhaar at all? Option: store only document type + last 4 digits + HMAC, or only type + HMAC. Record in an ADR. | UIDAI says masked values stay in the vault. | [UIDAI FAQ 2017](https://uidai.gov.in/images/resource/FAQs_Aadhaar_Data_Vault_v1_0_13122017.pdf) | MVP-fit (phase 04) |
| 5 | Use python-stdnum `mask()` and reject palindromes in tests. | Same logic as the library; fewer own bugs. | [stdnum source](https://sources.debian.org/src/python-stdnum/2.2-1/stdnum/in_/aadhaar.py) | MVP-fit |
| 6 | Read PhotoTOC TR-2002-17 formula exactly before coding `episodes.py`; add a content fallback when times look unreliable (large clusters). | Paper gives this fallback. PixelPal has a content sub-split only for big segments. | [TR-2002-17](https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf) | MVP-fit |
| 7 | Report BCubed and pairwise F for faces (already planned) and add a "merge rate" count from labelled pairs. | Standard metrics in face-clustering papers. | [arXiv 1706.05067](https://arxiv.org/pdf/1706.05067) | MVP-fit |
| 8 | Add a "tuning dial" for min faces and a "reset and re-run" command. | Immich ships this, and its guide says to start high and go lower. | [Immich guide](https://docs.immich.app/guides/better-facial-clusters) | MVP-fit |
| 9 | Benchmark vec0 on Windows at 10k/100k before trusting the 75 ms claim; keep NumPy fallback. | Claim not verified; ANN only in alpha. | [releases](https://github.com/asg017/sqlite-vec/releases) | MVP-fit (spike) |
| 10 | Copy TimelineQA's idea: template QA with aggregate and multi-hop categories. Already in §14; add "max/sum" style questions. | The benchmark has aggregates; plain retrieval fails there. | [arXiv 2306.01069](https://arxiv.org/abs/2306.01069) | MVP-fit |
| 11 | Replace the Mem0 issue citation in `architecture.md` §0 with a source I can open, or mark it as owner's note. | I could not find #4573. | — | MVP-fit |
| 12 | Run OCR search through FTS5 with masked text and offer an "OCR text" filter, like Immich. | Immich users get text search; cheap with existing FTS. | [Immich v2.2](https://immich.app/blog/v2.2.0-release) | Later |
| 13 | Evaluate SQLite3MultipleCiphers as a fallback to SQLCipher if S1 fails. | It is open and SQLCipher-compatible. | [Turso blog](https://turso.tech/blog/sqlite-encryption-what-developers-actually-use) | Later (fallback) |
| 14 | Compare with OmniQuery on its question types, to widen the QA set. | Open code for personal-memory QA. It uses RAG with an LLM, so it is a baseline only. | [OmniQuery](https://github.com/ljhnick/omniquery) | Later |
| 15 | Face + upper-body vectors for people with hidden faces. | Apple reports this helps. Needs another model. | [Apple ML](https://machinelearning.apple.com/research/recognizing-people-photos) | Later |
| 16 | Cloud-LLM Ask Photos comparison arm (B1/B2) as a reference. | Gives a "best cloud" baseline. Non-goal in default path. | [Ask Photos](https://blog.google/products/photos/ask-photos-google-io-2024/) | Later (phase 10) |

## Source list
Primary (official docs, specs, papers, first-party):
- Immich facial recognition: https://docs.immich.app/features/facial-recognition
- Immich better clusters: https://docs.immich.app/guides/better-facial-clusters
- Immich searching: https://docs.immich.app/features/searching
- Immich v2.2 (OCR): https://immich.app/blog/v2.2.0-release
- Apple ML, people recognition: https://machinelearning.apple.com/research/recognizing-people-photos
- Apple iPhone guide: https://support.apple.com/en-lk/guide/iphone/iph9c7ee918c/15.0/ios
- Google Ask Photos blog: https://blog.google/products/photos/ask-photos-google-io-2024/
- Google privacy hub: https://support.google.com/photos/answer/15344015
- PhotoPrism people docs: https://docs.photoprism.app/user-guide/organize/people
- PhotoPrism features: https://photoprism.app/features
- Ente ML: https://ente.com/ml/ · https://help.ente.io/photos/features/search-and-discovery
- digiKam faces: https://docs.digikam.org/en/maintenance_tools/maintenance_faces.html
- digiKam map search: https://docs.digikam.org/en/main_window/mapsearch_view.html
- PhotoTOC: https://www.microsoft.com/en-us/research/?p=155302 · https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf
- Cooper et al.: https://api.crossref.org/works/10.1145%2F1083314.1083317
- Cormack RRF: https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf
- Zep paper: https://arxiv.org/abs/2501.13956v1 · Graphiti: https://github.com/getzep/graphiti
- TimelineQA: https://arxiv.org/abs/2306.01069
- Mem0 paper: https://arxiv.org/abs/2504.19413
- LSC review: https://arxiv.org/abs/2506.06743
- Face clustering metrics: https://arxiv.org/pdf/1706.05067
- SQLCipher design: https://www.zetetic.net/sqlcipher/design · API: https://www.zetetic.net/sqlcipher/sqlcipher-api
- SQLCipher changelog: https://sources.debian.org/src/sqlcipher/4.14.0-1/CHANGELOG.md
- sqlite-vec repo/releases: https://github.com/asg017/sqlite-vec/releases
- SQLite FTS5: https://sqlite.org/fts5.html · WAL: https://www.sqlite.org/wal.html · pragma: https://www.sqlite.org/pragma.html
- python-stdnum: https://arthurdejong.org/python-stdnum/doc/2.2/stdnum.in_.aadhaar
- UIDAI ADV FAQ 2017: https://uidai.gov.in/images/resource/FAQs_Aadhaar_Data_Vault_v1_0_13122017.pdf
- UIDAI ADV FAQ v10: https://www.uidai.gov.in/images/FAQs_Aadhaar_Data_Vault_03112025_v10.pdf
- UIDAI VID circular: https://uidai.gov.in/images/resource/46Circular_for_Implementation_of_Virtual_ID_UID_Token_and_Limited_KYC_0001_compressed.pdf
- OmniQuery code: https://github.com/ljhnick/omniquery

Secondary (use with care):
- Notebookcheck on Photos face model: https://notebookcheck.net/google-photos-the-ai-search-needs-a-model-of-your-face.1404413.0.html
- NASCompares on Synology: https://nascompares.com/?p=66952
- antonz.org on secure delete / WAL: https://antonz.org/sqlite-secure-delete/
- Phoronix on SQLite 3.42: https://www.phoronix.com/news/SQLite-3.42
- Turso encryption blog: https://turso.tech/blog/sqlite-encryption-what-developers-actually-use
- sqlite-vec skill mirror: https://unpkg.com/seekmix@1.3.8/.agents/skills/sqlite-vec/references/tables.md
- Mem0 poisoning blog: https://mem0.ai/blog/memory-poisoning-how-bad-inputs-corrupt-your-ai-agent-s-memory

## Open items to check by reading the full page
1. FTS5 §6.13 exact `secure-delete` syntax.
2. PhotoTOC formula constants (17, ±10).
3. RRF `k = 60`.
4. UIDAI FAQ v10 text on storing masked numbers.
5. Official sqlite-vec docs on vec0 and its SQLCipher use.
6. QNAP photo features (no source found).

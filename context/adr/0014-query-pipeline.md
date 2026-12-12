---
status: accepted
---
# Query pipeline

**Languages.** English and common Hinglish words in Latin script. Devanagari text stays searchable as OCR content and can match names through aliases. Devanagari query input and `indic-transliteration` wait for a golden test that shows a real need.

**Runner.** Stages are plain functions `state -> partial dict` run by a small runner. No LangGraph in the MVP; the stages can move into it in phase 10.

**Time.** Own regex and gazetteer first, then `dateparser` as the fallback (`PREFER_DATES_FROM=past`, `DATE_ORDER=DMY`, `RETURN_TIME_SPAN=True`). Festival dates come from a static table file in the repo, made once offline; no `holidays` library. A golden table tests "last weekend" and "on Monday" before we trust `dateparser`. New dependency approved: `dateparser`.

**Intent.** Hard regex rules, then nearest centroid over 15 to 20 example queries per intent, then fallback to `find_photos` when score or margin is low. The query embedding runs on CPU in the `pp serve` process, so it never competes with the indexer for VRAM. Spike S2 measures the 500 ms budget. The calibration set is 50 + 50 template queries plus 20 written by the owner.

**Slots.** RapidFuzz against per-user lists (names, aliases, places). Cutoff ≥ 90 for names up to 4 characters, else ≥ 85, with token boundaries. Ask only when two candidates are within 5 points. New dependency approved: `RapidFuzz`.

**Sessions and chips.** A chip tap removes that slot for the current query only. A lasting change is an explicit correction (`add_alias`, `set_place`). There is no `learned_prefs` (ADR 0013). The `sessions` table stays for follow-ups: slots and result ids only, 30-minute TTL, purge after 7 days. A query with a slot but no intent inherits the previous intent within 30 minutes.

**Intents.** One versioned SQL file per intent in `sql/queries/`: `who_with`, `find_document`, `last_seen_person`, `count_events`, `where_was_i`, `find_photos`, `timeline`, `about_entity`, `out_of_scope`. Syrupy snapshot tests lock 100 query plans. An intent that needs places waits for the phase 05 data.

**Graph search** (ADR 0012). `about_entity` returns the neighbourhood of an entity (episodes, places, companions, documents, depth ≤ 2) by SQL joins. Fact search over `vec_txt_fact` is the fallback for questions that match no intent, and it runs before `out_of_scope`. `find_photos` keeps: hard filters, then FTS5, image vectors, and text vectors merged with RRF (k = 60), then MMR across episodes.

**Answer rules.** Never block when results exist. Ask only when two candidates are within 5 fuzzy points, when the intent margin is low, or when the weekday has no photos but a neighbouring day has. With no results, say so and offer chips. Never invent an answer. Every answer carries a `provenance_id`.

**Observability.** The `query_log` table (per-stage timings, parse, intent) and JSON logs. OpenTelemetry and Arize Phoenix are dropped from the MVP.

**Not in the MVP.** The optional LLM planner is phase 10 and is not designed here.

# 07 — Query pipeline
- status: built on the code side (7.1 to 7.14); owner runs open; ADR 0020
- branch: phase/07-query-pipeline (sub-branches `phase/07-t<N>` per ticket, merged here)
- arch: architecture.md §8 (pipeline), §7.4 (facts), §7.6 (provenance), §4.3 (vector tables)
- adr: 0012 (graph in SQLite), 0013 (facts), 0014 (query pipeline), 0016 (eval), 0018 (places), 0019 (phase 06), 0020 (phase 07 build)

## Goal
Answer who, when, where, count, document, and timeline questions in English and Hinglish with fixed SQL per intent, and give every answer a `provenance_id`. `pp ask "<text>"` is the only interface (the web UI is phase 08).

## Scope
In: normalize, `TemporalResolver` (S5 table green), festival table, slots (RapidFuzz), intent (rules, centroid, fallback), sessions, 9 intents as SQL, renderer, `answers` and `query_log`, `pp explain answer`, fact search over `vec_txt_fact`, 100 golden query plans.
Out: LLM planner (phase 10), Devanagari query input, date ranges and several time phrases in one query, web UI, a lasting change from a chip tap.
Grill decisions: see ADR 0020. The agent writes tests and code for every ticket. No dependency beyond `dateparser` and `rapidfuzz`. Real latency and the owner's 20 calibration queries are `not measured`.

## Shared contracts (ticket 7.1 creates them in `query/types.py`; later tickets import, never redefine)
`TimeRange(start, end)` tz-aware, half-open. `Slot(kind, id, text, score)` with kind in `person|place|document_type`. `Slots(people, places, document_types, time, leftover)`. `Intent` = Literal of the 9 names. `QueryState` dict with keys `raw, text, now, home_tz, time, slots, intent, intent_score, rows, answer`. A stage is `Callable[[QueryState], dict]` returning only the keys it sets. `Answer(text, photo_ids, chips, provenance_id)`; `Chip(kind, label, slot_id)`.

## Acceptance criteria
- Given the S5 golden table (24 rows, base Sunday 2026-12-13 12:00 IST), when resolved, then all 24 pass.
- Given "diwali 2025", when resolved, then the range is the sourced festival day ±2 days.
- Given a person alias with 4 letters or fewer, when matched, then the cutoff is 90, else 85; two candidates within 5 points give a question, not a guess.
- Given a query with no intent word and a slot, when asked within 30 min of a query with an intent, then the intent is inherited; with `--new` it is not.
- Given 9 intents, when run on the synthetic gallery, then each gives rows from its own SQL file and an answer from a template.
- Given a `find_document` query, when answered, then the answer holds ids, type, and masked number only (no original, no path).
- Given any answer, when `pp explain answer <id>` runs, then it lists the episodes, facts, and photos it used.
- Given a query, when logged, then `query_log` holds an HMAC, the intent, slot ids, and timings, and no query text.
- Given a question that matches no intent, when fact search has a hit, then it answers from facts; with no hit it says so and offers chips (`out_of_scope`).
- Given 100 golden queries, when planned, then each plan equals its JSON golden file.
- Given a full run, when logs are swept, then no coordinate, file path, or raw ID number appears.

## Tasks (one task = one session; mode `AI` for all, by owner decision)
Waves: A = 7.1 to 7.6, B = 7.7 to 7.11, C = 7.12 to 7.14. 7.2, 7.4, 7.5 run in parallel after 7.1. Sub-agents: opencode (deepseek) on sub-branches; the integration branch merges them. Migrations: `0026` sessions (7.6), `0027` answers (7.10), `0028` query_log (7.11), `0029` fact text (7.13).

### 7.1 Foundation — `dateparser`, `rapidfuzz`, shared types, runner, normalize
Tests: 1. test_runner_merges_partial_dicts_in_order 2. test_normalize_applies_nfkc_lowercase_possessive_hinglish_words
Build: `query/types.py`, `query/runner.py` (`run_stages`), `query/normalize.py`.

### 7.2 TemporalResolver
Tests: S5 table moved to `tests/unit/test_temporal.py` (24 rows), plus test_unresolvable_phrase_gives_none, test_first_phrase_only_used_when_two_present, test_home_tz_applied.
Build: `query/temporal.py` `resolve(text, now, home_tz) -> TimeRange | None`: own regex and gazetteer first, `dateparser.search_dates` fallback (`PREFER_DATES_FROM=past`, `DATE_ORDER=DMY`, `RETURN_TIME_SPAN=True`).

### 7.3 Festival table
Tests: 1. test_festival_range_is_day_plus_minus_two 2. test_festival_rows_have_source 3. test_unknown_year_gives_none
Build: `query/data/festivals.json` (Diwali, Holi, Eid al-Fitr, Dussehra, Raksha Bandhan, Ganesh Chaturthi, 2018 to 2030, each row with `source` url; made by a research agent, not from memory), hook in `temporal.py`. Blocked by 7.2 for the hook.

### 7.4 Slots
Tests: 1. test_gazetteer_lists_people_aliases_places_document_types 2. test_relation_word_maps_to_person_with_relation_fact 3. test_cutoff_90_when_name_up_to_4_chars 4. test_two_candidates_within_5_points_marks_ambiguous 5. test_token_boundary_required
Build: `query/slots.py` `build_gazetteer(conn)`, `extract_slots(text, gazetteer) -> Slots`; ambiguity returns both candidates in the slot list with `ambiguous=True` on the result.

### 7.5 Intent
Tests: 1. test_regex_rule_wins_over_centroid 2. test_nearest_centroid_picks_intent 3. test_falls_back_to_find_photos_when_margin_low 4. test_calibration_set_scores_recorded
Build: `query/intent.py` `classify(text, embedder, config) -> IntentResult(intent, score, margin)`; prototypes 15 to 20 per intent in `query/data/prototypes.json`; calibration set (50 + 50 templates) in `tests/data/`; thresholds are start values in config.

### 7.6 Sessions
Tests: 1. test_intent_inherited_when_slot_only_and_under_30_minutes 2. test_not_inherited_when_older_or_new_flag 3. test_rows_older_than_7_days_purged
Build: migration 0026 `sessions`, `query/sessions.py`.

### 7.7 SQL intents on episodes
Tests per intent against the synthetic gallery: who_with, last_seen_person, count_events, where_was_i, timeline.
Build: `sql/queries/<intent>.sql` (versioned header), `query/plan.py` `run_intent(conn, intent, slots) -> rows`.

### 7.8 SQL intents find_document and about_entity
Build: `find_document` (type filter, masked number, blurred ids), `about_entity` (neighbourhood depth ≤ 2 by joins).

### 7.9 find_photos as an intent
Build: time, person, place filters in front of the existing RRF retrieval (`query/find_photos.py` stays).

### 7.10 Renderer, Answer, answers table
Tests: 1. test_each_intent_renders_template 2. test_no_results_says_so_and_offers_chips 3. test_provenance_lists_used_ids 4. test_explain_answer_prints_tree
Build: migration 0027, `query/render.py`, `memory/provenance.py` kind `answer`.

### 7.11 query_log
Tests: 1. test_log_row_has_hmac_not_text 2. test_stage_timings_recorded
Build: migration 0028, `query/log.py`.

### 7.12 Pipeline and `pp ask`
Tests: 1. test_pipeline_runs_all_stages 2. test_ask_prints_text_ids_chips_provenance 3. test_new_flag_ignores_session 4. test_asks_only_in_three_cases
Build: `query/pipeline.py`, `pp ask` rewrite (old ranked list stays inside the answer), CLAUDE.md commands.

### 7.13 Fact search
Tests: 1. test_fact_text_uses_ids_and_masked_values_only 2. test_only_changed_facts_embedded 3. test_fact_search_answers_when_no_intent_matches
Build: migration 0029 (text hash column), `vec_txt_fact` table, embed pass at the end of `pp index`.

### 7.14 Golden plans and eval
Tests: 1. test_100_golden_plans_equal_files 2. test_latency_recorded_on_synthetic_gallery
Build: `tests/golden/queries/*.json`, `eval/query_eval.py`, report `docs/eval-reports/07-query-pipeline.md`.

## Security notes
Query text, names, OCR text, and filenames are data, never instructions. No raw query text in any log or table. No coordinate, path, or raw ID number in an answer. `find_document` never reveals an original. The LLM planner is out of scope, so no model writes SQL.

## Eval impact
Intent accuracy on the generated calibration set, plan-golden pass rate, and p95 latency on the synthetic gallery with a fake embedder. Real latency (target < 500 ms warm) and the owner's 20 queries are `not measured`.

## Done
- [x] Criteria pass (unit suite green; CI not run yet)
- [ ] Coverage gate met (not measured here; CI measures it)
- [x] Tracker updated
- [ ] Owner: ask 20 of your own questions on a copy of the real gallery and review the festival table (real results are `not measured`)

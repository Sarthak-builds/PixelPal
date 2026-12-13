# 06 — Facts, provenance, consolidation, deletion
- status: built on the code side (6.1 to 6.13, one bulk commit); owner runs open; ADR 0019
- branch: phase/06-facts-provenance-deletion
- arch: architecture.md §4 (layers, rules), §7.4 (facts), §7.5 (consolidation), §7.6 (provenance), §7.7 (corrections), §7.8 (deletion)
- adr: 0005 (deletion), 0012 (graph in SQLite), 0013 (facts, corrections, deletion, provenance), 0016 (eval), 0017 (HMAC), 0018 (places, home), 0019 (build decisions)

## Goal
Derive bi-temporal facts from existing rows, record where every derived row came from, run all derivation steps in one idempotent `pp consolidate`, and delete a photo, person, or document so that no trace stays in the DB files.

## Concepts
- Bi-temporal fact: world time (`valid_from`, `valid_to`) and record time (`recorded_at`, `expired_at`) → `memory/facts.py`
- Predicate registry as typed code (gate, cardinality) → `memory/predicates.py`
- Provenance graph and tree walk (`lineage`, `explain`) → `memory/provenance.py`
- Idempotent derivation by `input_hash` → `memory/derivations.py`
- Deletion closure and physical sweep → `memory/forget.py`

## Scope
In: `derivations`, `lineage`, `facts`, predicate registry, `explain`, corrections `confirm_fact`, `reject_fact`, `retract`, `state`, `holds_*` facts, `relation_to_self`, consolidation runner, `pp facts`, `pp explain`, `pp forget`, hard forget, `deletions` tombstones, forget rows in `audit_log`, coverage and precision metrics.
Out: `vec_txt_fact` (phase 07), `routine`, `profile_facts`, `user_rules`, LLM text (phase 10), UI (phase 08), forgetting from backups (warning only).
Grill decisions (2026-12-13): two waves (A = 6.1 to 6.10, B = 6.11 to 6.13). One `derivations` row per step run, not per output row. `fact_evidence` is dropped; `lineage` holds the evidence link and `support_count` is a cached count. The predicate registry is code, with no `predicates` table. A rejected fact blocks the triple `(subject, predicate, object)`, not the day bucket. `holds_*` has the document id as object and needs a confirmed self. User statements come from `pp correct state`. `lives_in` waits for phase 05. Consolidation stops at the first failed step; earlier steps stay. `retract` works on `user` facts only. Wave B defaults (agent, 2026-12-13, owner said do not stop; owner may change): (a) closure of a photo: delete its leaf rows and lineage links; delete every derived fact that depends on it (directly or through an episode) and every episode, trip link, and `episode_people` row that held it; the next consolidation builds them again from the photos that stay. (b) `corrections` rows that name the photo or its faces are deleted inside the forget transaction (the append-only triggers are dropped and restored in that transaction). (c) forget of a document forgets each of its photos, deletes the document row, its detections and `number_hmac`, and adds a tombstone of the keyed HMAC of `(doc_type, number_hmac)` so the `docs` stage does not make the entity again.
ADR edits in this branch: 0013 (no `fact_evidence`, no `predicates` table), 0012 (no `vec_txt_fact` in phase 06); architecture §4.1 and §7.5 follow.

## Acceptance criteria
- Given a step re-run with the same `input_hash`, when run, then zero rows are written.
- Given a fact, when `pp explain fact <id>` runs, then the tree reaches at least one photo hash, with process, version, confidence, and trust tier per node.
- Given a new `one` fact with another object, when committed, then the old fact has `valid_to` and `expired_at` set and `superseded_by` points to the new one.
- Given a fact with `support_count` under its gate, when consolidated, then no fact row exists.
- Given `reject_fact`, when consolidation runs again, then no fact with that triple appears; a later `confirm_fact` lifts the block.
- Given `retract` on a derived fact, when run, then it is refused with a message that names `reject`.
- Given a document and no confirmed self, when consolidated, then no `holds_*` fact exists and no error occurs.
- Given a document fact, when any table is read, then no ID number appears, not even masked, in `facts`.
- Given a failed step, when `pp consolidate` runs, then it stops, exits with code 1, and keeps earlier steps.
- Given all facts, when `pp doctor` runs, then provenance coverage is 100%.
- Given `pp forget photo <id>`, when done, then the sweep over all tables, shadow tables, `-wal`, `-shm` finds no canary and a tombstone blocks re-ingest.
- Given a forgotten person, when done, then the photos stay, face rows and vectors are gone, and tombstones `(content_hash, 'faces')` exist.
- Given any forget, when done, then one `audit_log` row exists and no raw identifier is in it.
- Given a log output of a full run, when swept, then no raw ID number and no coordinate appear.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Owner decision 2026-12-13: for phase 06 the agent writes tests and code for every ticket (all modes act as `AI`). Wave B still waits for the open grill points.
Order: wave A = 6.1 to 6.7, then 6.8 to 6.10 after phase 05 merges. Wave B = 6.11 to 6.13, after wave A is measured and the open grill points are settled. 6.2 and 6.3 run in parallel after 6.1. Sub-agents only for `AI` tickets, in worktree branches; commits, push, PR, and new dependencies need the owner's yes each time. No real data. Venvs and caches on D:.
Migrations (phase 05 holds 0016 to 0021): `0022` `derivations`, `lineage` (6.1); `0023` `facts` (6.3); `0024` `deletions` (6.11); `0025` audit event `forget` (6.13).

### 6.1 Derivations and lineage — AI
Tests: 1. test_derivation_row_written_when_step_runs 2. test_no_rows_written_when_input_hash_same 3. test_lineage_links_output_to_inputs
Build: migration 0022, `memory/derivations.py` (write helper, `input_hash`).

### 6.2 `explain` — You-test
Blocked by: 6.1.
Tests: 1. test_explain_reaches_photo_hash_when_lineage_complete 2. test_explain_marks_gap_when_link_missing 3. test_explain_lists_trust_tier_per_node
Build: `memory/provenance.py`, `pp explain <kind> <id>`.

### 6.3 Facts store — You-test
Blocked by: 6.1.
Tests: 1. test_upsert_extends_valid_to_when_same_fact_key 2. test_one_predicate_closes_older_fact 3. test_current_read_excludes_expired 4. test_as_known_read_returns_old_view 5. test_fact_below_gate_not_committed 6. test_unknown_predicate_refused
Build: migration 0023, `memory/predicates.py`, `memory/facts.py`.

### 6.4 Fact corrections — You-test
Blocked by: 6.3.
Tests: 1. test_reject_blocks_triple_when_rederived 2. test_confirm_lifts_block 3. test_retract_refused_when_fact_derived 4. test_corrections_replay_in_id_order
Build: `confirm_fact`, `reject_fact`, `retract` in `memory/corrections.py`, `pp correct` subcommands.

### 6.5 `holds_*` facts — You-test
Blocked by: 6.3, 6.4.
Tests: 1. test_holds_fact_created_when_document_checksum_valid 2. test_no_fact_when_self_unconfirmed 3. test_fact_object_is_document_id_not_number 4. test_valid_from_is_first_seen_photo_time
Build: step in `memory/facts.py`.

### 6.6 User statements — AI
Blocked by: 6.3, 6.4.
Tests: 1. test_state_writes_user_fact_when_object_in_list 2. test_state_refused_when_object_unknown 3. test_state_fact_survives_rebuild
Build: `pp correct state`, relation list in config.

### 6.7 Consolidation runner and `pp facts` — AI
Blocked by: 6.5, 6.6.
Tests: 1. test_steps_run_in_order 2. test_runner_stops_at_first_failed_step 3. test_rerun_writes_zero_rows 4. test_facts_lists_counts_without_values
Build: runner in `memory/consolidate.py`, `pp consolidate` wiring, `pp facts`. Update the Commands section of CLAUDE.md.

### 6.8 Episode facts — You-test
Blocked by: 6.7 and phase 05 (5.5, 5.7).
Tests: 1. test_companion_fact_after_three_episodes_on_two_days 2. test_visits_fact_after_two_episodes_at_place 3. test_home_area_only_when_owner_confirmed
Build: steps for `companion_of`, `visits`, `home_area`.

### 6.9 `lives_in` — AI
Blocked by: 6.6 and phase 05 (5.3).
Tests: 1. test_lives_in_object_is_place 2. test_lives_in_refused_when_place_unknown
Build: `lives_in` in `pp correct state`.

### 6.10 Metrics — AI
Blocked by: 6.7 and phase 05 (5.4).
Tests: 1. test_coverage_is_full_when_every_fact_has_lineage 2. test_doctor_fails_when_fact_without_lineage 3. test_precision_recorded_on_synthetic_gallery
Build: coverage check in `pp doctor`, `eval/metrics/facts.py`.

### 6.11 Hard forget: photo — You
Blocked by: 6.7 and the open grill points.
Tests: 1. test_closure_finds_dependents_when_lineage_walked 2. test_leaf_rows_gone_after_forget 3. test_tombstone_blocks_reingest 4. test_sweep_finds_no_canary_in_db_wal_shm
Build: migration 0024, `memory/forget.py`, `VACUUM`, `wal_checkpoint(TRUNCATE)`, thumbnail and crop delete.

### 6.12 Hard forget: person and document — You
Blocked by: 6.11.
Tests: 1. test_person_forget_keeps_photos 2. test_face_tombstones_block_recluster 3. test_document_forget_removes_hmac_and_photos
Build: extend `memory/forget.py`.

### 6.13 `pp forget`, audit, backup warning — AI
Blocked by: 6.12.
Tests: 1. test_forget_writes_audit_row_without_identifier 2. test_forget_warns_when_older_backups_exist 3. test_deletion_canary_golden
Build: `pp forget <photo|person|document> <id>`, warning, golden test.

## Interfaces
`record_derivation(conn, step, version, params, input_hash, *, now) -> DerivationId | None`; `add_lineage(conn, derivation_id, output, inputs) -> None`; `upsert_fact(draft) -> FactId`; `current_facts(at) -> list[Fact]`; `explain(kind, id) -> ProvenanceTree`; `run_consolidation(steps) -> RunReport`; `forget(kind, id) -> DeletionReport`.

## Security notes
No raw ID number in `facts`, `lineage`, `deletions`, `audit_log`, logs, or test output. Tombstones hold keyed HMACs only. `llm_generated` rows are never read (firewall, architecture §4.2). Forget runs in one transaction and ends with the physical sweep. Backups count as incomplete deletion until they rotate.

## Eval impact
Provenance coverage (target 100%), fact precision and junk rate on the synthetic gallery (junk target < 2%), hard-forget residues (target 0). Real-data values are `not measured` until the owner's run.

## Done
- [x] Criteria pass (unit suite green; CI not run yet)
- [ ] Coverage gate met (not measured here; CI measures it)
- [x] Tracker updated
- [ ] Owner: run `pp forget` and `pp facts` on a real copy of the gallery (real results are `not measured`)

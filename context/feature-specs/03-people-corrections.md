# 03 — People and corrections
- status: done on the code side (PR #14 merged 2026-12-13); owner's real-face runs open
- branch: phase/03-people-corrections
- arch: architecture.md §6 (faces), §7.1, §7.7, §9
- adr: 0009 (faces, spike S3), 0011 (assignment, no auto-merge), 0013 (corrections), 0016 (eval)

## Goal
Detect and embed faces, assign them to people incrementally, keep exemplars, queue low-margin items, confirm "self" once, and support replayable user corrections.

## Concepts
- Incremental core-point clustering (Immich docs, `person.service.ts`) → `memory/faces_assign.py`
- Exemplar sets beat centroids (Apple ML) → `memory/faces_assign.py`
- Manual labels survive re-cluster (Immich `assign_source`) → `memory/corrections.py`
- Clustering metrics: BCubed, merge rate (arXiv 1706.05067) → `eval/metrics/`

## Scope
In: YuNet + SFace stages, `vec_face_sface`, face crops, `assign_new_faces`, exemplar refresh, review queue, corrections (`assign_face`, `not_this_person`, `merge_person`, `split_person`, `rename`, `add_alias`, `confirm_self`), replay, `pp consolidate`, CLI people and review (`pp people`, `pp review`, `pp correct`).
Out: documents, facts, episodes, HTTP routes and pages (phase 08, ADR 0015).
Grill decisions (2026-12-13): cosine threshold starts at 0.363 in config (OpenCV reference); the merge-rate criterion is `not measured` until the owner runs S3 and the local check. `opencv-python-headless` approved as extra `faces`; models on D:, hashes in config, CPU only. A face crop is a 112 px JPEG blob without EXIF in the DB, deleted by hard forget. `pp consolidate` runs: assign faces, refresh exemplars, propose merges, queue low-margin items; `pp index` calls it at the end. Eval: generator gets injected face vectors with known identities and a harder siblings setting; real merge rate stays a local run.

## Acceptance criteria
- Given synthetic face vectors with known identities (injected L0), when clustered, then BCubed F1 is recorded as a baseline.
- Given the owner's private labelled set (about 200 faces, outside the repo, local run only), when clustered, then merge rate < 1% of persons.
- Given user-assigned faces, when a forced full re-cluster runs, then 100% of `assign_source = 'user'` faces are unchanged.
- Given a merge, a forced re-cluster with a new model id, and a replay, when done, then every user assignment survives.
- Given a `not_this_person` row, when the assigner runs, then it never assigns that pair.
- Given a low-margin face, when assigned, then it appears in the review queue.
- Given proposed merges, when `pp consolidate` runs, then none is applied without a user action.
- Given a self proposal, when no user confirms it, then no query uses "me".
- Given a correction on a face, when stored, then it points to `(content_hash, face_index)`, not to an auto-made id.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order: wave A = 3.1, 3.6; wave B = 3.2, then 3.3 and 3.4 in parallel; wave C = 3.5. Owner switched 3.2 to 3.4 to `AI` on 2026-12-13. Sub-agent rules as in phase 02 (worktree commits, merge into `phase/03-people-corrections`; push, PR, new dependency need the owner's yes; stop after 2 failed attempts; no real faces).
Migrations: `0008` faces + `vec_face_sface` (3.1); `0009` persons, exemplars, `corrections` table (3.2; the not-this-person test needs it); `0010` `review_items` (3.3); `0011` `person_aliases` and `persons.is_self` (3.4, added for `add_alias` and `confirm_self`). 3.5 adds no tables. `review_items.kind` is `merge`, `low_margin` or `self`.

### 3.1 Face detect and embed stage — AI
Tests (TDD order): 1. test_small_face_stored_but_marked_unclustered 2. test_embedding_is_unit_norm 3. test_quality_uses_detector_score_and_size
Build: `perception/faces.py`, `faces` table, `vec_face_sface`.

### 3.2 Incremental assignment — AI (was You-test)
Tests (ADR 0011): 1. test_face_joins_person_of_nearest_exemplar 2. test_core_point_creates_hidden_person 3. test_non_core_face_is_deferred 4. test_not_this_person_pair_is_skipped
Build: `memory/faces_assign.py`. AI explains, gives the test list, and waits for my tests.

### 3.3 Exemplars and merge proposals — AI (was You-test)
Tests: 1. test_exemplars_are_diverse_when_refreshed 2. test_merge_is_proposed_not_applied
Build: exemplar refresh and merge proposals inside the consolidation pass (`pp consolidate`; no scheduler, ADR 0011).

### 3.4 Corrections and replay — AI (was You-test)
Tests: 1. test_user_assignment_survives_recluster 2. test_merge_leaves_tombstone 3. test_replay_restores_corrections_in_order 4. test_split_assigns_selected_faces_to_new_person
Build: `memory/corrections.py`.

### 3.5 Review queue and people page — AI
Tests: 1. test_low_margin_face_enters_queue 2. test_yes_answer_writes_correction
Build: CLI `pp people`, `pp review`, `pp correct` (HTTP routes move to phase 08).

### 3.6 Face metrics — AI
Tests: 1. test_bcubed_f1_is_one_for_perfect_clustering
Build: `eval/metrics/faces.py`.

## Interfaces
`assign_new_faces(writer, face_ids, params, *, now)` (`AssignParams.from_settings`; start values in config); `apply_correction(op, **args) -> correction_id` (ops include `confirm_self`); `replay_corrections(since=0)`.

## Security notes
Face crops stay local and are deleted by hard forget. The MVP has no egress channel (ADR 0015). Real faces never enter tests or the repo.

## Eval impact
First faces gate numbers for the evaluation report.

Built notes (2026-12-13): `face_assignments` has no foreign key to `faces` (the stage re-inserts faces). A merge answered `no` only closes the review item (no correction op). Not measured: merge rate on the owner's real faces, S3 threshold (0.363 is a start value), a real-model face run beyond one public image. Measured on synthetic vectors (`docs/eval-reports/phase-03-faces.md`): precision 1.0, merge rate 0, but recall 0.38 to 0.45 (about 56 persons for 10 identities), because the KNN looks at 10 neighbours; merge proposals must repair this. Known limit: `not_this_person` follows merges but not a model person rebuilt under a new id after a re-cluster.

## Done
- [x] Criteria pass, CI green (real-face criteria `not measured`)
- [ ] Coverage gate met (94% at merge)
- [x] Tracker updated

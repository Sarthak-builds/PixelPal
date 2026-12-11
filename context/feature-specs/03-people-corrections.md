# 03 — People and corrections
- status: not started
- branch: phase/03-people-corrections
- arch: architecture.md §7.1, §7.7, §9

## Goal
Detect and embed faces, assign them to people incrementally, keep exemplars, queue low-margin items, and support replayable user corrections.

## Concepts
- Incremental core-point clustering (Immich docs, `person.service.ts`) → `memory/faces_assign.py`
- Exemplar sets beat centroids (Apple ML) → `memory/faces_assign.py`
- Manual labels survive re-cluster (Immich `assign_source`) → `memory/corrections.py`
- Clustering metrics: BCubed, merge rate (arXiv 1706.05067) → `eval/metrics/`

## Scope
In: YuNet + SFace stages, `vec_face_sface`, `assign_new_faces`, exemplar refresh, review queue, corrections (`assign_face`, `not_this_person`, `merge_person`, `split_person`, `rename`, `add_alias`), replay, people page.
Out: documents, facts, episodes.

## Acceptance criteria
- Given the DigiFace fixture, when faces are clustered, then BCubed F1 is recorded as a baseline.
- Given the fixture, when clustered, then merge rate < 1% of persons.
- Given user-assigned faces, when a forced full re-cluster runs, then 100% of `assign_source = 'user'` faces are unchanged.
- Given a merge, a forced re-cluster with a new model id, and a replay, when done, then every user assignment survives.
- Given a `not_this_person` row, when the assigner runs, then it never assigns that pair.
- Given a low-margin face, when assigned, then it appears in the review queue.
- Given proposed merges, when the nightly pass runs, then none is applied without a user action.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews

### 3.1 Face detect and embed stage — AI
Tests (TDD order): 1. test_small_face_stored_but_marked_unclustered 2. test_embedding_is_unit_norm
Build: `perception/faces.py`, `faces` table, `vec_face_sface`.

### 3.2 Incremental assignment — You
Tests: 1. test_face_joins_person_of_nearest_exemplar 2. test_core_point_creates_hidden_person 3. test_non_core_face_is_deferred 4. test_not_this_person_pair_is_skipped
Build: `memory/faces_assign.py`. AI hints and reviews only.

### 3.3 Exemplars and merge proposals — You-test
Tests: 1. test_exemplars_are_diverse_when_refreshed 2. test_merge_is_proposed_not_applied
Build: exemplar refresh, nightly pass.

### 3.4 Corrections and replay — You-test
Tests: 1. test_user_assignment_survives_recluster 2. test_merge_leaves_tombstone 3. test_replay_restores_corrections_in_order 4. test_split_assigns_selected_faces_to_new_person
Build: `memory/corrections.py`.

### 3.5 Review queue and people page — AI
Tests: 1. test_low_margin_face_enters_queue 2. test_yes_answer_writes_correction
Build: `/people`, `/review` routes (minimal, unstyled).

### 3.6 Face metrics — AI
Tests: 1. test_bcubed_f1_is_one_for_perfect_clustering
Build: `eval/metrics/faces.py`.

## Interfaces
`assign_new_faces(face_ids, *, max_dist, min_faces=3, margin_min=0.05)`; `apply_correction(op, **args) -> correction_id`; `replay_corrections(since=0)`.

## Security notes
Face crops stay local and are deleted by hard forget. Face data never goes to Telegram or MCP.

## Eval impact
First faces gate numbers for the evaluation report.

## Done
- [ ] Criteria pass, CI green
- [ ] Coverage gate met
- [ ] Tracker updated

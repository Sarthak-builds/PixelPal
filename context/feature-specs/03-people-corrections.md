# 03 — People and corrections
- status: not started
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
In: YuNet + SFace stages, `vec_face_sface`, `assign_new_faces`, exemplar refresh, review queue, corrections (`assign_face`, `not_this_person`, `merge_person`, `split_person`, `rename`, `add_alias`), replay, people page.
Out: documents, facts, episodes.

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

### 3.1 Face detect and embed stage — AI
Tests (TDD order): 1. test_small_face_stored_but_marked_unclustered 2. test_embedding_is_unit_norm 3. test_quality_uses_detector_score_and_size
Build: `perception/faces.py`, `faces` table, `vec_face_sface`.

### 3.2 Incremental assignment — You-test
Tests (ADR 0011): 1. test_face_joins_person_of_nearest_exemplar 2. test_core_point_creates_hidden_person 3. test_non_core_face_is_deferred 4. test_not_this_person_pair_is_skipped
Build: `memory/faces_assign.py`. AI explains, gives the test list, and waits for my tests.

### 3.3 Exemplars and merge proposals — You-test
Tests: 1. test_exemplars_are_diverse_when_refreshed 2. test_merge_is_proposed_not_applied
Build: exemplar refresh and merge proposals inside the consolidation pass (`pp consolidate`; no scheduler, ADR 0011).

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
Face crops stay local and are deleted by hard forget. The MVP has no egress channel (ADR 0015). Real faces never enter tests or the repo.

## Eval impact
First faces gate numbers for the evaluation report.

## Done
- [ ] Criteria pass, CI green
- [ ] Coverage gate met
- [ ] Tracker updated

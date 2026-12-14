# 09 — Evaluation release
- status: built, PR #22 open (owner review pending); drift notes at the end
- branch: phase/09-evaluation-release
- arch: architecture.md §15 (eval); ADR 0016 (method), ADR 0002 (CI tiers)
- adr: 0016 (arms, bootstrap, tiers, private data), 0002 (CI)

## Goal
Prove or reject goal 4: SQL over episodes beats plain vector retrieval on count and when-last questions. Produce one command, `pp eval`, one CI smoke gate, and one committed report. Every number comes from a run; anything needing real data stays `not measured`.

## Concepts
- Arms A0–A5 as switches over the same pipeline → `eval/arms.py`
- Bootstrap confidence interval (resampling, 95%) → `eval/metrics/bootstrap.py`
- Ranking metrics: recall@k, MRR, nDCG, Jaccard → `eval/metrics/retrieval.py`
- Template questions with ground-truth answers, split by persona or month → `eval/generator/questions.py`
- Versioned run record (JSON plus `run.jsonl`) → `eval/runs.py`

## Scope
In: metrics, run record, scaled generator, 8 question categories, arms, `pp eval`, hypotheses file, scale runs, tier-2 CI job, success-table scripts, report.
Out: LLM baselines B1 and B2 (phase 10), real-data tiers 3 and 4 (owner runs them; results stay `not measured`), a release tag, a README, `scikit-learn`.
Grill decisions (2026-12-14, recommended answers):
- Agent never reads real gallery data (CLAUDE.md §9). Only aggregates are committed.
- Arms are configs of the existing pipeline, not new retrieval code. A0 is the one new baseline (metadata SQL).
- Hypotheses are committed before the first arm run. A failed hypothesis or gate is reported as failed.
- Scale runs (10k, 50k, 100k) use injected observations and random unit vectors; the agent may run 10k, the owner runs the rest.
- A gate or target changes only through an ADR.
- No new dependency. `numpy` only. `syrupy` only if a snapshot test needs it (ask first).
- All tickets mode `AI`. Haiku sub-agents build question categories and report tables; the main agent builds metrics, arms, runner, `pp eval`. One commit per phase, asked first.

## Acceptance criteria
- Given a fixed seed, when the generator runs twice, then photos, ground truth, and questions are identical.
- Given 100 or more questions in each of 8 categories, when generated, then no persona or month appears in both the dev and test split.
- Given arm A0 to A5, when a question runs, then the arm uses only the parts its definition allows.
- Given per-question scores of two arms, when compared, then a 95% bootstrap interval of the mean difference is reported with the seed.
- Given the hypotheses file, when the first arm run starts, then the file is already committed (git log shows it first).
- Given `pp eval --tier 2`, when run, then it finishes in under 10 minutes on 500 photos and exits non-zero when a gate fails.
- Given a run, when finished, then `eval/results/<sha>-<seed>.json` and `run.jsonl` per arm exist; the report holds no name, path, document number, or photo id.
- Given the DB after a full synthetic run, when swept, then it holds 0 raw ID numbers, provenance coverage is 100%, and hard-forget residue is 0.
- Given 10k injected photos, when queried, then p95 for query and vector search is recorded (targets: 500 ms and 150 ms).
- Given a metric in `project-overview.md`, when filled, then it links to a committed report; unmeasured metrics keep `not measured`.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order: 9.1, 9.2, 9.3 first. 9.10 before any run in 9.6. 9.4 categories can run as parallel Haiku sub-agents after 9.3. Push, PR, and edits to `.github/workflows/ci.yml` need the owner's yes.

### 9.1 Ranking metrics and bootstrap — AI
Tests: 1. test_recall_at_k_when_hits_in_top_k 2. test_mrr_when_first_hit_is_third 3. test_ndcg_is_one_when_ranking_is_ideal 4. test_jaccard_when_sets_overlap 5. test_bootstrap_interval_is_repeatable_when_seed_fixed 6. test_bootstrap_interval_contains_zero_when_arms_equal
Build: `eval/metrics/retrieval.py`, `eval/metrics/bootstrap.py` (numpy).

### 9.2 Run record and shared helpers — AI
Tests: 1. test_run_record_has_sha_seed_and_metrics 2. test_run_jsonl_has_one_line_per_question 3. test_report_has_no_photo_id_or_path
Build: `eval/runs.py` (one `git_sha`, JSON writer, markdown report writer; replace the copies in each `*_eval.py`).

### 9.3 Scaled, parameterised generator — AI
Tests: 1. test_gallery_is_identical_when_seed_is_same 2. test_gallery_has_requested_photo_count 3. test_each_persona_has_episodes_in_many_months 4. test_documents_and_ocr_text_are_injected
Build: `generate_gallery(seed, photos=500, personas=N)`, injected OCR text and image-vector stand-ins, ground truth for facts and episodes. Keep the old small gallery for old tests.

### 9.4 Question generator, 8 categories — AI (Haiku per category)
Tests per category: 1. test_gold_answer_matches_ground_truth 2. test_question_count_is_at_least_100 3. test_split_has_no_shared_persona_or_month
Build: `eval/generator/questions.py` and one template module per category: who_with, when_last, document_fetch, count, temporal_order, knowledge_update, abstention, about_entity.

### 9.5 Arms A0–A5 — AI
Tests: 1. test_a0_uses_metadata_sql_only 2. test_a1_uses_image_vectors_only 3. test_a2_adds_ocr_and_fts 4. test_a3_adds_person_filters 5. test_a4_adds_episode_runners 6. test_a5_runs_full_pipeline
Build: `eval/arms.py` (`ArmConfig`, per-arm DB population), a small `arm` switch in `PipelineDeps` (RRF weights, slot filters, intent runners). No retrieval logic is copied.

### 9.10 Hypotheses first — AI
Tests: 1. test_hypotheses_file_exists_before_run
Build: `docs/eval-reports/09-hypotheses.md`: OCR drives documents, faces drive who-with, episodes plus SQL drive count and when-last. Commit before 9.6.

### 9.6 Arm runner and comparison — AI
Tests: 1. test_each_arm_scores_every_question 2. test_comparison_reports_interval_for_a5_over_a1 3. test_abstention_counts_as_correct_when_gold_is_none
Build: `eval/run_arms.py`, scores per category, bootstrap differences.

### 9.7 `pp eval` — AI
Tests: 1. test_eval_exits_nonzero_when_gate_fails 2. test_eval_tier2_writes_run_record 3. test_eval_prints_no_photo_id
Build: `pp eval --tier 2|3`, wiring to existing `*_eval.py` modules.

### 9.8 Scale and latency — AI
Tests: 1. test_injected_gallery_has_requested_size 2. test_latency_report_has_p95_for_query_and_vector
Build: `eval/scale.py` (10k, 50k, 100k injected rows, random unit vectors); the agent runs 10k only.

### 9.9 Tier-2 CI job — AI
Tests: 1. test_gate_file_lists_every_metric_gate 2. test_smoke_eval_finishes_under_budget
Build: second job in `.github/workflows/ci.yml` (needs the owner's yes), `eval/gates.toml` (gates: boundary F1 ≥ 0.85, who_with Jaccard ≥ 0.8, document F1 ≥ 0.95, junk rate < 2%).

### 9.11 Success-table scripts — AI
Tests: 1. test_sweep_finds_no_raw_id_number 2. test_provenance_coverage_is_full 3. test_forget_residue_is_zero
Build: `eval/safety_eval.py` using existing sweep, explain, and forget functions.

### 9.12 Report and overview — AI
Tests: 1. test_report_links_every_filled_metric
Build: `docs/eval-reports/09-evaluation.md` and `09-release.md`; fill `project-overview.md` values only from reports.

## Interfaces
`uv run pp eval --tier 2` (CI smoke), `--tier 3` (owner, full), `--seed N`, `--out DIR`. Arms run from `python -m eval.run_arms --arms A0..A5`. Config: gates in `eval/gates.toml`; sizes in `Settings`.

## Security notes
No real data, no names, paths, document numbers, or photo ids in any committed file. `eval/results/` and `eval/private/` stay git-ignored. Specimen cards stay watermarked SPECIMEN with invalid checksums.

## Eval impact
This phase is the eval. Results on synthetic data prove the method, not real-gallery quality. Real values stay `not measured` until the owner runs tiers 3 and 4.

## Built notes and drift (2026-12-14)
- Split rule: by persona when the question has one, else by month (ADR 0016). Months can appear in both splits for persona questions. `temporal_order` has only 4 test questions.
- Hypotheses H2 (faces drive who-with) is badly formed: who-with needs episodes. H5 and H6 fail. All reported in `docs/eval-reports/09-evaluation.md`.
- The eval code sits in `eval/` beside `src/`; `pp eval` finds it from the repo checkout (like `sql/`). Tier 4 is not built.
- Arms A1 and A2 use `FakeEmbedder`, so they are near chance; a real-model run is the owner's.
- Added: `PipelineDeps.arm` (eval switches, default off), `memory`-free eval code, `eval/gates.toml` (7 gates).
- Not built: `pp eval --arm`, a tier-2 time-budget test (the run takes 13.6 s, reported), a `pp eval` run-record test.
- Tier-2 CI job added to `.github/workflows/ci.yml` (owner approved 2026-12-14); `syrupy` not needed.

## Done
All criteria green; ruff, mypy, and tests shown; report committed; tracker updated; owner approves.

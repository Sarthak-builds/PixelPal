# Phase 09 — Evaluation (synthetic data)

- base commit: 69b5850 plus the uncommitted phase 09 work (final sha is in the phase commit)
- data: `generate_world(seed, 500 photos, 8 personas)` for seeds 1, 2, 3; 2,258 template questions in 8 categories (at least 100 each); split by persona or month, never random
- command: `uv run python -m eval.run_arms --seeds 1 2 3 --photos 500`
- hypotheses: [09-hypotheses.md](09-hypotheses.md), committed before this run (commit 69b5850)
- embedder: `FakeEmbedder` (no model). The vector arms A1 and A2 are near chance. Nothing here is a real-gallery result.

## Test-split mean score per arm and category
| arm | who_with | when_last | document_fetch | count | temporal_order | knowledge_update | abstention | about_entity |
|---|---|---|---|---|---|---|---|---|
| A0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| A1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.786 | 0.000 |
| A2 | 0.000 | 0.000 | 0.655 | 0.000 | 0.000 | 0.000 | 0.786 | 0.000 |
| A3 | 0.000 | 0.000 | 0.655 | 0.000 | 0.000 | 0.000 | 0.786 | 0.000 |
| A4 | 0.973 | 0.827 | 0.655 | 0.971 | 0.000 | 0.000 | 1.000 | 0.545 |
| A5 | 0.973 | 0.827 | 0.655 | 0.971 | 0.000 | 0.000 | 1.000 | 0.545 |
| test questions | 183 | 81 | 66 | 204 | 4 | 81 | 42 | 39 |

## Hypotheses (95% bootstrap, 10,000 resamples, test split)
| # | arms | category | mean difference | 95% interval | result |
|---|---|---|---|---|---|
| H1 | A2 over A1 | document_fetch | 0.655 | [0.545, 0.759] | holds |
| H2 | A3 over A2 | who_with | 0.000 | [0.000, 0.000] | **fails** |
| H3 | A5 over A1 | count | 0.971 | [0.946, 0.990] | holds |
| H4 | A5 over A1 | when_last | 0.827 | [0.741, 0.901] | holds |
| H5 | A5 | abstention (needs ≥ 0.9) | 1.000 | n/a | holds (re-run 2026-12-22, see below) |
| H6 | A5 | knowledge_update (needs ≥ 0.9) | 0.000 | n/a | **fails** |

**Goal 4:** H3 and H4 hold, so on synthetic data SQL over episodes beats plain vector retrieval on count and when-last questions. Read this with care: a vector arm returns photos, not numbers or dates, so it cannot answer these questions at all. The result shows the layer exists and works. It does not show a close contest.

## Why three hypotheses failed (not hidden; H5 fixed later, see its entry)
- **H2 (faces drive who-with):** the hypothesis was badly formed. Faces alone give photos of one person. Who-with needs co-presence inside an episode, so A3 scores the same as A2 and only A4 (episodes) answers. Faces matter only through episodes.
- **H5 (abstention 0.786 at first run, 1.000 after the fix):** only `count_events` failed (0 of 8 questions on an unknown place). It always returned one row, `{count: 0}`, so the answer read "I found 0 events" and was not a decline. Fix: a zero count with no resolved place or person now returns no rows, so the answer declines. A zero count for a resolved place or person stays a true zero. A first, wider fix that declined every zero dropped count from 0.971 to 0.824, so it was narrowed. Re-run on seeds 1 2 3, same command, base sha ee7e7cf plus the uncommitted fix: abstention 1.000 for A4 and A5, and every other cell is unchanged. Later, the three-way split was built: a zero count is now an unknown-name decline, a no-photos-in-period decline, or a true zero. The same run on the base without documents (ADR 0025; other question set, so not comparable to the table above): count A4 and A5 0.947 before, 0.956 after; abstention 1.000 before and after. The gain comes from a time fix: a bare year such as "in 2025" was read as 1 January only.
- **H6 (knowledge update 0.000):** the pipeline has no way to answer "where does X go to the gym". The category tests a fact predicate the product does not have. It needs redesign when state facts are exposed to queries.
- **temporal_order:** all arms score 0.000, and the test split has only 4 questions (the month split key clusters in a few months). The pipeline has no before/after answerer. The verdict is not meaningful.

## Parse rate (A5 answered, not abstained)
who_with 0.995 · when_last 1.000 · document_fetch 1.000 · count 1.000 · temporal_order 1.000 · knowledge_update 0.873 · about_entity 1.000. A high parse rate means the parser read the question, not that the answer is right.

## Safety checks (`eval.safety_eval`, seed 1)
| Check | Result | Target |
|---|---|---|
| Raw ID numbers in the database (Verhoeff sweep) | 0 | 0 |
| Provenance coverage of answers with photos (22 traced) | 1.000 | 1.000 |
| Tables holding a forgotten photo after compaction | 0 | 0 |

## Tier-2 gates (`uv run pp eval --tier 2`, 13.6 s)
boundary F1 0.909 (≥ 0.85) · who_with A5 0.987 (≥ 0.8) · document F1 1.000 (≥ 0.95) · fact junk rate 0.000 (< 2%) · raw ID numbers 0 · provenance coverage 1.000 · forget residue 0. All 7 pass. The tier-2 who_with sample is small (13 test questions).

## Scale (injected, random unit vectors; `eval.scale`)
| Photos | Query p50 / p95 ms | Vector p50 / p95 ms | Verdict |
|---|---|---|---|
| 10,000 | 4.0 / 8.1 | 17.11 / 19.13 | n/a (targets are for 100k) |
| 50,000 | not measured | not measured | not measured |
| 100,000 | not measured | not measured | not measured |

Query timing uses the fake embedder, so it leaves out model time.

## Not measured (owner runs these on the real gallery)
| Tier | Measure | Value |
|---|---|---|
| real gallery | quality of H1 to H6 | not measured |
| real models | OCR document recall, face who-with Jaccard | not measured |
| scale | 50k and 100k rows on the owner's machine | not measured |
| UI | page timings, launcher start | not measured |

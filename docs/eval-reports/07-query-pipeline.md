# Phase 07 query pipeline eval (synthetic gallery)

- git sha: 7fecc50
- command: `uv run python -m eval.query_eval --out docs/eval-reports/07-query-pipeline.md`
- data: the synthetic gallery (seed 1) in memory; the 100 golden queries of `tests/golden/queries.py`; a fake embedder (no model, no real data).

| Measure | Value |
|---|---|
| Queries run (2 rounds, warm) | 200 |
| Pipeline p50 (fake embedder) | 2.28 ms |
| Pipeline p95 (fake embedder) | 5.84 ms |
| Target (architecture.md section 15) | < 500 ms, real model, warm |
| Intent accuracy, held-out 50 (bag-of-words fake) | 0.94 |
| Golden plans equal their files | 100 of 100 (`test_query_golden.py`) |

Per-stage p95:

| Stage | p95 ms |
|---|---|
| normalize | 0.05 |
| time | 1.53 |
| slots | 1.72 |
| intent | 0.48 |
| plan | 2.96 |
| render | 0.78 |

| Other runs | Result |
|---|---|
| Latency with the real embedding model, warm | not measured |
| Intent accuracy with the real embedding model | not measured |
| The owner's 20 own calibration queries | not measured |
| Fact search quality on a real gallery | not measured |

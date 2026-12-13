# Phase 06 facts eval (synthetic gallery)

- git sha: 9d926dd
- command: `uv run python -m eval.facts_eval --out docs/eval-reports/06-facts-provenance-deletion.md`
- seeds: 1, 2, 3
- data: injected people and place observations from `eval/generator/gallery.py`; the
  real segmenter and fact step run. No real data, no models.
- truth: `visits` = a POI in 2+ true episodes; `companion_of` = a person in 3+ true
  episodes on 2+ days. Targets: junk rate < 2%, provenance coverage 100% (ADR 0016).

| Seed | Facts | Visits precision | Visits recall | Companion precision | Companion recall | Facts without photo evidence |
|---|---|---|---|---|---|---|
| 1 | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 0 |
| 2 | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 0 |
| 3 | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 0 |

| Other runs | Result |
|---|---|
| Fact precision and junk rate on the owner's real gallery | not measured |
| Hard-forget residues on real data | not measured |

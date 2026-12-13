# Phase 05 places and episodes eval (synthetic gallery)

- git sha: 279ec2a
- command: `uv run python -m eval.places_episodes_eval --out docs/eval-reports/05-places-episodes.md`
- seeds: 1, 2, 3
- data: injected observations from `eval/generator/gallery.py` (fake points in open sea,
  fake POIs placed from the plan). No real data, no models.
- Boundary F1 tolerance: ±15 min. Target: 0.85 (ADR 0016).

| Seed | Path | Precision | Recall | F1 |
|---|---|---|---|---|
| 1 | segmenter | 1.000 | 0.833 | 0.909 |
| 1 | database | 1.000 | 0.833 | 0.909 |
| 2 | segmenter | 1.000 | 0.833 | 0.909 |
| 2 | database | 1.000 | 0.833 | 0.909 |
| 3 | segmenter | 1.000 | 0.833 | 0.909 |
| 3 | database | 1.000 | 0.833 | 0.909 |

| Seed | Geotagged photos | Place top-1 |
|---|---|---|
| 1 | 33 | 1.000 |
| 2 | 33 | 1.000 |
| 3 | 33 | 1.000 |

- `segmenter`: `segment()` on the photos. `database`: `photos` rows through the whole
  `consolidate` pass. The gallery photos carry no place keys, so the place merge rule
  is not part of these numbers.
- Place top-1: `lookup_places` then `choose_place`, against the fake POI of the plan.
  Photos lie within about 21 m of their POI and the nearest other POI is 300 m away, so
  this checks the code path, not real-world coverage.

| Other runs | Result |
|---|---|
| Boundary F1 on the owner's real gallery | not measured |
| Place top-1 on real photos | not measured |
| Real cafe coverage of the reference file | not measured |

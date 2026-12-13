# Phase 03 face clustering baseline (synthetic faces)

- git sha: bce4add
- seed: 1, photos: 300, identities: 10
- data: injected unit vectors (`eval/generator/faces.py`), 128 dimensions. No images, no models.
- method: `assign_faces` twice on an in-memory migrated DB, Settings defaults. BCubed, merge rate
  and split rate are scored on assigned faces only (`eval/metrics/faces.py`).
- `siblings` rows: the centres of `id00` and `id01` have the stated cosine.

| Setting | Faces | Assigned | Persons | BCubed P | BCubed R | BCubed F1 | Merge rate | Split rate |
|---|---|---|---|---|---|---|---|---|
| default noise | 609 | 609 | 56 | 1.000 | 0.449 | 0.620 | 0.000 | 1.000 |
| siblings, centre cosine 0.8 | 609 | 609 | 66 | 1.000 | 0.382 | 0.552 | 0.000 | 1.000 |
| siblings, centre cosine 0.95 | 609 | 609 | 67 | 1.000 | 0.380 | 0.551 | 0.000 | 1.000 |

| Measure | Value |
|---|---|
| Merge rate, real faces (SFace on the owner's labelled faces) | not measured |

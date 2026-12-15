# Phase 09 — Hypotheses (written before any arm run)

Date: 2026-12-14. Method: ADR 0016. Data: synthetic gallery, injected observations. These statements are fixed before the first run. A hypothesis that fails is reported as failed.

| # | Hypothesis | Arms compared | Metric | Counts as holding when |
|---|---|---|---|---|
| H1 | OCR text drives document questions | A2 over A1 | recall@10, `document_fetch` | 95% bootstrap interval of the difference stays above 0 |
| H2 | Faces drive who-with questions | A3 over A2 | Jaccard, `who_with` | interval stays above 0 |
| H3 | Episodes plus SQL drive count questions | A5 over A1 | exact-match, `count` | interval stays above 0 |
| H4 | Episodes plus SQL drive when-last questions | A5 over A1 | exact-match, `when_last` | interval stays above 0 |
| H5 | Abstention is correct when no evidence exists | A5 | accuracy, `abstention` | at least 0.9 |
| H6 | Facts keep the latest value after an update | A5 | exact-match, `knowledge_update` | at least 0.9 |

Goal 4 (overview) holds only if H3 and H4 both hold. If an interval contains 0, the result is reported as it is.

Fixed before the run: seeds 1 to 3, at least 100 questions per category, split by persona or month (never random), 95% bootstrap with 10,000 resamples and a fixed seed.

Not tested here (needs real data, owner runs): quality on the real gallery, real-model OCR and face accuracy. These stay `not measured`.

- 2026-12-14: H1 was removed by ADR 0025 (documents and OCR are out of the main line). Arm A2 (OCR and FTS) was removed with it, so H2 (A3 over A2) is `not measured` until the owner redefines its comparison.

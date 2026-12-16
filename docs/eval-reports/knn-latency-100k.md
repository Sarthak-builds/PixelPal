# KNN latency at 100,000 vectors

Test: `tests/unit/test_knn_latency.py` (marker `integration`). Budget: p95 under 150 ms.

## Setup
- 100,000 random unit vectors, 768 dimensions, table `vec_img_eg2_768` (sqlite-vec, encrypted DB).
- 100 random queries, top 100 (`sql/queries/find_photos_rrf_knn_img.sql`).
- Machine: owner laptop (RTX 2050 4 GB, 15.7 GB RAM), other programs open. Run date 2026-12-16.

## Result (measured)
| Filter | p50 | p95 | max |
|---|---|---|---|
| One year, run 1 | 2352 ms | 2530 ms | 2842 ms |
| One year, run 2 | 2373 ms | 2474 ms | 2512 ms |
| All years, run 1 | 2455 ms | 2580 ms | 2692 ms |

The test fails: p95 is about 2.5 s against the 150 ms budget. The result is stable, so the test is not flaky.
The year filter does not change the time: the scan reads all vectors in both cases.
Inserting the 100,000 vectors took 8.8 s.

## Meaning
- At the current gallery size (883 photos) search time is not a problem. Not measured at 883 photos.
- The budget is not met at 100,000 photos on this laptop. The test stays unchanged.

## Options for a later phase (each needs a quality check and an ADR)
1. Use fewer vector dimensions for search.
2. Narrow the candidates before the vector scan.
3. Use an approximate index.

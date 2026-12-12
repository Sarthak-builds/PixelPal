# S2 results: EmbeddingGemma 2 on the 4 GB laptop GPU

Run date: 2026-12-13. Machine: Windows 11, RTX 2050 (4096 MiB, about 400 MiB used by other programs), 15.7 GB RAM, i5-12450H.
Stack: torch 2.11.0+cu128, sentence-transformers 6.3.0, model `google/embeddinggemma-2` (audio encoder off, so text + image only).
Scripts: `s2_embed.py`, `test_s2_embed.py` (2 tests, pass), `s2_embed_bench.py`. Raw logs, outside the repo: `D:\pixelpal-cache\s2_bench2.log` (this table) and `s2_bench.log` (first run, batch-32 row).
Inputs are 256 x 256 synthetic images (fake data). Real photos need decode and resize first, so real speed is lower. Not measured.

## The four facts ADR 0009 asked S2 to confirm

| Fact | Result |
|---|---|
| The model exists as written | **pass.** The repo is readable without a Hugging Face token (15 files). Source: the model card in the cache. |
| Image and text vectors share one space | **pass, small check.** A red image is nearer to "a solid red image" (0.765) than to "a solid blue image" (0.670); a blue image is nearer to blue (0.766) than to red (0.689). Only 2 images and 2 captions. |
| It fits in 4 GB | **partly.** bf16 with budget 280 fits (peak 1447 MiB at batch 8, 2036 MiB at batch 16). Budget 1120 did not fit at batch 8 (peak 4278 MiB over 8 images) or fp32 batch 4 (4595 MiB over 4 images). Batch 1 or 2 was not tried. |
| The speed is acceptable | **Not decided.** bf16 budget 280 ran at 2.7 img/s on synthetic 256 x 256 images. 10,000 photos would take about 62 minutes (10000 / 2.7) only if real photos match that. Real photos (decode, resize) are not measured, and the ADR gives no speed threshold. |

## GPU table (100 synthetic images, time cap 90 s per config)

| dtype | budget | batch | img/s | NaN | peak VRAM (MiB) | Note |
|---|---|---|---|---|---|---|
| bf16 | 280 | 8 | 2.72 | 0 | 1447 | full 100 images |
| bf16 | 280 | 16 | 2.68 | 0 | 2036 | full 100 images |
| bf16 | 280 | 32 | 0.6 | 0 | 3458 | from the first live-log run, full 100 images, `D:\pixelpal-cache\s2_bench.log`; a server restart cancelled that run. Not rerun. The card is nearly full and speed collapses |
| bf16 | 1120 | 8 | 0.06 | 0 | 4278 | partial (8 images, cap hit); memory spills past the card |
| fp32 | 280 | 8 | 0.74 | 0 | 2754 | partial (72 images, cap hit) |
| fp32 | 1120 | 4 | 0.01 | 0 | 4595 | partial (4 images, cap hit) |

Deviation from the spec grid ("batch 8/16/32 in bf16 and fp32, budgets 280 and 1120"): the grid was cut and capped, because slow configs filled the page file on C: and nearly stopped Windows. Batch 32 comes from one earlier run. fp32 and budget 1120 ran at batch 8 or smaller only. Budget 1120 at batch 1 or 2 was not tried.

## Other numbers

| Check | Result |
|---|---|
| bf16 vs fp32 cosine, budget 280 (72 images) | min and mean print as 1.0000 (rounded to 4 decimals, so min ≥ 0.99995; spec: ≥ 0.99) **pass**. Budget 1120 had only 4 images: too few to say. |
| NaN count in bf16 | 0 in every config |
| bf16 vector norms | 0.9979 to 1.0018, largest error 2.1e-3 (8 images, from the failing run of the unit-norm test; not in the benchmark log). That test, with a 1e-3 limit, failed until `embed_images` renormalised in float32. The test now checks the renormalised output |
| CPU image embedding, fp32, budget 280 | 0.11 img/s (about 9 s per image). Not usable |
| CPU text query, fp32 | p50 75 ms, p95 80 ms (budget: `architecture.md` §15, structured intents p95 < 500 ms including one query embedding) |

## What this means (facts, for the ADR)
- Use bf16 with budget 280 and batch 8 to 16 on this machine. fp32 is 3.7 times slower than bf16 (0.74 vs 2.7 img/s) and gives the same cosine.
- Store vectors as float32, renormalised after encoding.
- Image embedding needs the GPU. Text query embedding on the CPU takes about 75 ms, which fits the 500 ms query budget in ADR 0014.
- The planned `vec_img_eg2_768_hi` table (budget 1120, document-like images) does not work on this GPU at batch 8. Options: batch 1 or 2, a lower budget between 280 and 1120, or CPU for the few document images. None of these was measured.
- Batch size 32 and budget 1120 push memory past 4 GB. Free space on C: fell from 7.9 GB to 0.2 GB while the benchmark ran, and rose to 9.8 GB after it stopped. Spill of GPU memory into RAM and the page file is the likely cause (not proven).

## What this does not prove (still open)
- Speed on real photos (decode, resize, large files).
- Budget 1120 at batch 1 or 2, and any budget between 280 and 1120.
- Whether the shared-space check holds on real photos and real captions (recall@k comes in phase 02).
- Lint: `ruff check spikes` passes. mypy not run.

## ADR draft (for the owner to finalise in task 0.7)
Decision: keep EmbeddingGemma 2 (text and image, audio off) in bf16 with vision budget 280 as the default. Mark budget 1120 as not feasible on a 4 GB GPU at batch 8; decide the document-image route in phase 04. Store float32 vectors, renormalised. Revisit if real-photo speed makes first indexing unreasonable (fallback in ADR 0009: SigLIP 2 base).

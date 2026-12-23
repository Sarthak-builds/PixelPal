# Spike S7: SmolVLM captions on a 4 GB GPU

Date: 2026-12-22. Script: `spikes/s7_smolvlm.py`. Hardware: RTX 2050, 4096 MiB. torch 2.11.0+cu128,
transformers 5.27.1 (spikes venv; no new dependency). bf16. Image longest edge 512, no image splitting.
Data: 50 fake images (25 drawn scenes, 25 SPECIMEN-style cards). No real photos.

## Method
A plain "reply with JSON" prompt gave 0 of 2 valid JSON on the 500M model (diagnostic run). So each
caption field has its own short prompt (4 generations per image, 40 new tokens each) and code builds
the JSON. The JSON is valid by construction. "caption_usable" means scene, objects and activity are
not empty.

## Results
| Model | Embedder loaded | caption_usable | s/img p50 | s/img p95 | peak alloc | GPU free after |
|---|---|---|---|---|---|---|
| SmolVLM-500M | no | 50/50 | 3.20 | 5.92 | 1025 MiB | 2218 MiB |
| SmolVLM-500M | yes (859 MiB) | 50/50 | 3.50 | 6.28 | 1874 MiB | 1370 MiB |
| SmolVLM-256M | no | 50/50 | 6.85 | 19.46 | 533 MiB | 2712 MiB |
| SmolVLM-256M | yes | not measured | not measured | not measured | not measured | not measured |

The last row failed: the process ended with a host `MemoryError` (system RAM, not GPU) while the
256M model ran next to the embedder. Cause not found. The 256M timing was also slower than 500M
(p95 19 s); a RAM or page-file problem is the likely reason, not measured.

## What this shows
- 500M fits next to the embedder with 1370 MiB of VRAM left. No GPU out-of-memory error.
- Speed is about 3.2 to 3.5 s per image. Arithmetic: 10,000 photos is about 9 hours. A one-time
  batch, but it is slow. Not measured on real photos or with the face model loaded.
- The face model and OCR were not loaded, so the full index-time memory is not measured.

## What this does not show
- Caption quality: **not measured**. The fake scenes give junk captions ("Circle.", "Equal."). Quality
  needs the owner's real photos on the owner's machine.
- Hallucination rate: **not measured**.

## Scope note (2026-12-23, after ADR 0025)
`main` removed OCR, documents and the ID masker (ADR 0025), after this spike was run on the older
tree. The `text_seen` field and the masker rule below are therefore **out of scope**. Phase 10
captions keep only scene, objects and activity, and the model is not asked to read text. The finding
is kept because it explains why `text_seen` is dropped.

## Finding for the design
On the fake cards the model copied the card text into the caption, including the fake number
("No. 3714068150" in `objects`). A real card would put a raw ID number into a caption. Rule for the
phase 10 spec: SUPERSEDED by the scope note above. The masker no longer exists, so the fix is to drop
`text_seen` and never ask the model to read text. A caption must not hold digits copied from an image.

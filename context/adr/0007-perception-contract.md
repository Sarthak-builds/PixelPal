---
status: accepted
---
# Perception contract, hardware use, idempotence, thumbnails

**Contract.** Each perception stage is a pure function: bytes and parameters in, typed value out. No DB access. Each model (embedder, face detector, face embedder, OCR) sits behind a Protocol. Unit tests use fakes, so no test needs a model or a GPU.

**Hardware.** Target machine: 4 GB VRAM, about 16 GB RAM. One model at a time, one worker per model. The embedder uses the GPU only if it fits and bf16 works; otherwise CPU. Face and OCR models run on CPU first. Device and dtype are config values. Never fp16 (silent NaN). Spike S2 measures real speed and memory.

**Idempotence.** Each result is keyed by `(content_hash, stage, model_id)`. A re-run with the same `model_id` writes zero rows. A new `model_id` writes new rows beside the old ones.

**Thumbnails.** 256 px JPEG blobs inside the encrypted DB, not loose files on disk. Document thumbnails are blurred first. HEIC goes through the pinned `pillow-heif`.

**Deferred.** Document detection goes to the phase 04 grill (it depends on the Aadhaar legal check). Places go to the phase 05 grill. Captions are not in the MVP (phase 10).

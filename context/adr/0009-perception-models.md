---
status: accepted
---
# Perception models (plan, gated by spikes)

**Embedder.** EmbeddingGemma 2 (text and image in one 768-d space). Fallback: SigLIP 2 base. Spike S2 must confirm: the model exists as written, image and text vectors share one space, it fits in 4 GB, the speed is acceptable. Model IDs live in config. The S2 result gets its own ADR.

**Faces.** YuNet (score ≥ 0.7) and SFace. Faces under 40 px are stored as observations but not clustered. All thresholds are start values in config, calibrated on about 200 labelled faces from the owner's gallery. That labelled set stays outside the repo and is never committed.

**OCR.** PaddleOCR PP-OCRv5 mobile; fallback RapidOCR. Runs only on screenshots, document-like images, and photos with detected text boxes. English and Hindi (Devanagari) only; Kannada and Bengali are out of scope. Text is masked in memory before any write. Raw OCR text never reaches the DB, a log, or a test output. The research found no benchmark for Indian ID photos, so spike S4 measures it. The face threshold comes from spike S3.

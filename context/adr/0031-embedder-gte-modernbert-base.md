---
status: accepted
---
# Embedder: gte-modernbert-base, behind a Protocol

**Decision (owner, 2026-12-24).** The default text embedder is `Alibaba-NLP/gte-modernbert-base` as int8 ONNX (about 150 MB, Apache-2.0, 8,192 tokens, CLS pooling, L2 normalise, no query prefix). Runner-up: `ibm-granite/granite-embedding-small-english-r2` (about 52 MB, third-party ONNX build). Tiny fallback: `Snowflake/snowflake-arctic-embed-s` (34 MB, 384 dimensions). The size cap is 350 MB at int8. The model ID, file hash and dimension live in config (CLAUDE.md §9). The embedder sits behind a Protocol, so a swap invalidates only the embed stage.

**Why.** The owner asked for the smallest model with the highest accuracy and chose to rely on published results, not a local benchmark. In one table where IBM ran every model with the same method, `gte-modernbert-base` had the best code score (CoIR 71.5) and the second-best retrieval, and it reads long chunks. Source and numbers: `research_notes/Local file memory graph strategy/embedder_choice.md`.

**Rejected.** Qwen3-Embedding-0.6B (614 MB, over the cap; kept as an optional accuracy pack). jina v3/v5 (CC BY-NC). EmbeddingGemma (309 MB, 2,048 tokens, Gemma licence; replaces the photo-era choice, ADR 0009).

**Limits (not measured).** No CPU speed or RAM figure for any candidate. The granite ONNX build is third-party and its accuracy is unverified. Scores come from different benchmark versions. The MTEB leaderboard could not be read. Phase 24 (images) may add a second model; this ADR covers text only.

**Consequences.** The torch and sentence-transformers stack of the photo era is replaced by `onnxruntime` and `tokenizers` in phase 18. Both need the owner's approval at that point. The vector dimension is 768 (384 for the fallback).

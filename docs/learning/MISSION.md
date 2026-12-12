# Mission: PixelPal memory layer

## Why
I am building PixelPal, a local memory for my photo gallery. I want to understand the memory layer well enough to write its core code myself and to explain every design choice. The code is the proof that I learned it.

## Success looks like
- I can say, for any table, which layer it belongs to (L0 to L4) and whether it can be rebuilt.
- I can write the tests for episode segmentation, face assignment, and fact closure before I see the code.
- I can explain bi-temporal facts, lineage, provenance, and the trust firewall with an example from my own gallery.
- I can say why each ADR choice was made and what would make me change it.

## Constraints
- Learning happens while building. Lessons are short and tied to the next task in `context/feature-specs/`.
- Language: ASD-STE100 simplified English (CLAUDE.md §1).
- Design source of truth: `context/architecture.md` and `context/adr/`. A lesson links to them and never copies them.
- No real gallery data in lessons. Use made-up examples.

## Out of scope
- Perception models (faces, OCR, embeddings) beyond what the memory layer needs.
- The web UI, the launcher, and Android.
- LLM planner and LLM memory (phase 10).

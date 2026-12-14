---
status: accepted
---
# People core: documents, text reading and PIN are removed; embeddings stay

**Decision (owner, 2026-12-14).** PixelPal narrows to the people core: faces, people, places, events, and time. Documents, text reading (OCR), ID-number masking, the PIN and reveal flow, blurred "sensitive" photos, and search by words inside photos are **removed from the main line**, not switched off. **EmbeddingGemma stays** (owner decision, 2026-12-14): it powers search by meaning ("beach", "a dog") and the query-intent fallback. It does not identify faces (SFace does). Only its text embedding of OCR text goes.

**Why.** A real run on the owner's gallery showed that document detection produced false cards (a checksum alone matched phone and payment numbers), that text and documents were not the goal, and that the embedding stack is the main cost in size and complexity. Size: the embedding stack (torch, CUDA) stays for now; a smaller image-and-text model is a later research item (`docs/research/app-size-and-models.md`).

**Nothing is lost.** The tag `archive/documents-and-text-v1` and the branch `archive/documents-and-text` hold the full code, tests, ADRs and migrations of phases 00 to 13 (merge `a53c129`). Restore: `git switch -c restore-docs archive/documents-and-text-v1`.

**Rules for the cut.**
- Applied migrations are never edited. A new migration drops the unused tables.
- Faces on ID photos: with documents gone, no photo is held back from the People page. This is accepted.
- The recovery code stays (it protects the database key). Forget stays for photos and people (typed word, no PIN).
- Queries use rules, filters (person, place, time) and the image-embedding meaning search. There is no search by words inside photos.
- ADR 0014 (query pipeline) and ADR 0017 (OCR masking) are superseded by this ADR for the main line. They stay as history.

---
status: accepted
---
# Reveal of `other` photos and launcher library

**Context.** Phase 04 blurs `other`-type photos but gives no reveal. Spike S6: `tkinter` starts in 145 ms but cannot show our HTML; `pywebview` starts in 3.2 s and can.

**Decisions (owner, 2026-12-14).**
1. `other`-type photos can be revealed with the PIN, with the same flow, token, and audit row as documents (ADR 0015).
2. Passport and licence patterns keep masking all OCR text. Pages show masked text only.
3. The launcher uses `pywebview`, as optional extra `launcher`. It loads the same HTML as the browser. The hotkey is a config value. `Ctrl+Alt+Space` is taken on the owner's machine, so the default differs.
4. `httpx` is a dev dependency, for the FastAPI test client.

**Consequences.** The 3.2 s launcher start is accepted for the MVP and revisited with a measured need. A new library for the graph view needs a new approval.

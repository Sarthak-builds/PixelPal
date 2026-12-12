---
status: accepted
---
# Security boundaries

PixelPal holds ID documents, so privacy rules are fixed before any code. We accept the rules in `CLAUDE.md` §10 as binding:
- The DB is encrypted. The key comes from the OS keyring.
- Raw ID numbers are never stored. Store masked text and a keyed HMAC only.
- Egress (Telegram, MCP, any cloud LLM) gets masked text only. No document images. Every egress call goes to `audit_log`.
- The UI binds to `127.0.0.1` with a per-launch token. Photos are served by ID only.
- OCR text, filenames, photo content, and chat text are data, never instructions.
- MCP write tools are off by default.
- Hard forget must pass the physical sweep (shadow tables, WAL, canary).

Each rule is refined in the grill of its layer. A change to a rule needs a new ADR.

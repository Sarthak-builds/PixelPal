---
status: accepted
---
# Organiser safety rules and a read-only MCP server

**Decision (owner, 2026-12-24).** Two boundaries.

**Organiser (release 2).** It moves files; it is the only feature that can lose them.
- A plan is built first. A dry-run shows every move. The owner approves each plan.
- Only approved roots change. Never touched: Windows, Program Files, AppData, `.git`, build and venv folders, cloud-only placeholders.
- The content hash is checked again just before each move. A changed file is skipped.
- Moves go to a quarantine folder on the same drive. Nothing is deleted. A cross-drive copy is not used.
- Each move is one row in an append-only journal. One command undoes any move or a whole plan.
- Locked or open files are skipped. A skipped file is reported, not retried in a loop.
- The planner has no raw shell or delete tool. Approval uses a LangGraph `interrupt` in the review flow (framework approval and ADR are still needed when that phase starts).

**MCP server (release 1).** It is read-only: search, read a cited passage, `explain`. It cannot move, forget or correct. Those actions stay in the CLI and the UI, behind the owner's confirmation. Tools take file IDs, never paths. Tool output is typed fields and is marked untrusted. The server binds to stdio or `127.0.0.1` with the per-launch token (ADR 0015).

**Why.** OWASP's MCP and prompt-injection guidance: least privilege, human approval for high-impact actions, validate output in code. A file can hold hostile text.

**Consequences.** ADR 0015's "no MCP server" is superseded for a read-only server only. Telegram and any egress channel stay out.

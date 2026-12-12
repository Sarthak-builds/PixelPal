---
status: accepted
---
# Interfaces: floating launcher and local web UI

**Scope change.** Telegram and MCP are out. No egress channel exists in the MVP. The egress rules in ADR 0001 stay in force for any future channel, and a new channel needs a new ADR.

**Floating launcher.** A small app for laptops: a global hotkey opens a floating search box that calls the local API and shows the answer card and photos. It is our own window, not a plug-in of Windows Search or Spotlight. Spike S4 picks the libraries (each needs owner approval) and tests the hotkey and popup on Windows. Native integration (Windows Search, PowerToys Command Palette, Core Spotlight) is out of the MVP and is revisited after phase 09 with a measured need. Not verified: Windows Search providers appear limited to web providers, and Core Spotlight needs a native Swift app.

**Local web UI.** FastAPI, Jinja2, and HTMX, with no frontend build and no TypeScript. HTMX is a vendored file, not from a CDN. The launcher and the browser pages load the same HTML. A small JS library is added only if the graph view ships. Runs on `127.0.0.1:8000` (config); it fails to start if the port is busy. New dependencies approved: `fastapi`, `uvicorn`, `jinja2`.

**Local auth.** `pp serve` opens the browser with a one-time token in the URL. The server sets an HttpOnly, SameSite=Strict cookie and redirects, so the token leaves the URL. Only `Host: 127.0.0.1:<port>` is accepted (DNS rebinding). Every POST needs a CSRF header.

**Photo serving.** By ID only; never a path from a request; no `StaticFiles` on the photo folder. Thumbnails come from DB blobs and carry no EXIF or GPS. `/full/{photo_id}` streams the original file to the local UI with the token. Sensitive photos are blurred without a reveal token.

**PIN reveal.** The PIN is hashed with stdlib `hashlib.scrypt` (no extra dependency) and set in `pp init`. A correct PIN gives a 5-minute reveal token held in memory only. After 5 wrong tries the lock lasts 15 minutes with growing delays. All numbers are start values in config.

**Hard forget in the UI.** Needs the PIN. Flow: dry-run count, typed confirmation, run, then the sweep report and the backup warning (ADR 0013).

**Audit log.** One `audit_log` row for every reveal, forget, and failed PIN try: time, route, keyed HMAC of the request, result count, status. Never query text, photo content, or names.

**Screen order (phase 08).** Fill `context/design.md` first with `design-system-create`. Then: launcher search box, search and answer card, people and corrections, review queue, why (provenance tree), reveal and forget, jobs, graph view last. The graph view is cut if the earlier screens run long.

**Tests.** Every route runs through the FastAPI test client. Path-traversal fuzz tests on `/thumb` and `/full` allow only 404. Tests cover the token, the Host header, and CSRF. A test checks that no response, log, or `audit_log` row holds a raw ID number. Accessibility is checked with the `web-design-guidelines` skill.

**Platforms.** Windows only through phase 09. Code stays OS-neutral (`pathlib`, `keyring`, config paths). A Mac port is a new phase after the MVP with its own spike (`sqlcipher3-wheels` and model speed on Mac are not verified). The phone app stays the phase 11 Android spike. iOS stays a non-goal until phase 11.

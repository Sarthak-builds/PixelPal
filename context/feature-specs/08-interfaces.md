# 08 — Interfaces
- status: done (PR #21 merged); drift notes at the end
- branch: phase/08-interfaces (start from `main` after 06 and 07 merge)
- arch: architecture.md §3 (api/ and launcher hold no business logic), §10 (security)
- adr: 0001 (security), 0013 (forget, provenance), 0015 (interfaces), 0021 (reveal of `other`, launcher library)

## Goal
Show the memory in a local web UI and a floating launcher. The owner can search, read an answer with sources, fix people and places, answer review cards, see why an answer holds, reveal a sensitive photo with the PIN, and hard-forget.

## Concepts
- Local token auth, cookie, Host check (DNS rebinding), CSRF header → `api/auth.py`
- Serve by ID only; no path from a request → `api/photos.py`
- scrypt PIN hash, lock with growing delay, in-memory reveal token → `api/pin.py`
- HTMX partial pages, vendored file → `api/templates/`
- Audit log with keyed HMAC, no content → `memory/audit.py` (phase 06 owns the table)

## Scope
In: `pp serve`, auth, `/thumb` and `/full`, search and answer card, people and corrections, review queue, why tree, jobs (read-only), PIN, reveal, hard forget, launcher, `context/design.md`. Graph view is task 8.12 and is cut first.
Out: any egress channel, run or stop controls for jobs, Mac and iOS, native OS search, map UI, new query logic (phase 07).
Grill decisions (2026-12-14):
- Build starts only after phases 06 and 07 are on `main`.
- `other`-type photos can be revealed with the PIN, same flow as documents (ADR 0021).
- Passport and licence patterns keep masking all OCR text; `doc show` pages show masked text only.
- Launcher uses `pywebview` as extra `launcher` (ADR 0021). Hotkey is a config value; `Ctrl+Alt+Space` is taken here, so the default differs.
- `httpx` is a dev dependency (test client). `fastapi`, `uvicorn`, `jinja2` are already approved.
- Reveal token is per session (5 min), not per photo. All limits are config start values.
- Haiku sub-agents build screens (8.4 to 8.8). Security tickets (8.2, 8.3, 8.9, 8.10) use a stronger model with review. 8.1 is interactive.
- One commit per phase when done (owner rule). Ask before commit, push, PR.

## Acceptance criteria
- Given `pp serve`, when started, then the browser opens with a one-time token; the cookie is HttpOnly and SameSite=Strict; the token leaves the URL.
- Given a request with another Host or no cookie, when sent, then it gets 4xx.
- Given a POST without the CSRF header, when sent, then it gets 403.
- Given `/thumb` or `/full` with a path-like id, when fuzzed, then only 404 returns.
- Given a sensitive photo and no reveal token, when its thumbnail loads, then it is blurred.
- Given a query, when searched, then the card shows answer text, up to 24 thumbnails (config), a why link, and a source line per result. No result shows the reason, not a guess.
- Given a correction action, when posted, then a result line shows and undo uses the correction log.
- Given a review item, when "no answer" is chosen, then nothing changes.
- Given a wrong PIN 5 times, when tried, then the lock lasts 15 min with growing delays (config).
- Given a correct PIN, when entered, then a 5-minute reveal token exists in memory only.
- Given hard forget, when run, then it needs PIN, dry-run count, typed word; then shows the sweep report and the backup warning.
- Given any response, log, or `audit_log` row, when swept, then no raw ID number and no query text appears.
- Given every route, when tested, then it runs through the FastAPI test client.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order: wave A = 8.1 to 8.3. Wave B = 8.4 to 8.8 (Haiku), after wave A is green. Wave C = 8.9 to 8.12. Push, PR need the owner's yes.

### 8.1 Design system — You
Build: run `design-system-create`; fill `context/design.md`. Owner picks the look.

### 8.2 Server skeleton and auth — AI
Tests: 1. test_token_exchanged_for_cookie_when_url_token_valid 2. test_request_rejected_when_host_is_not_loopback 3. test_post_rejected_when_csrf_header_missing 4. test_start_fails_when_port_busy
Build: `api/app.py`, `api/auth.py`, `pp serve`.

### 8.3 Photo serving — AI
Tests: 1. test_only_404_when_id_is_path_like 2. test_thumb_has_no_exif_when_served 3. test_sensitive_thumb_blurred_when_no_reveal_token
Build: `api/photos.py` (`/thumb/{id}`, `/full/{id}`).

### 8.4 Search and answer card — AI (Haiku)
Tests: 1. test_card_lists_sources_when_results_exist 2. test_card_gives_reason_when_no_result 3. test_page_size_follows_config
Build: search route, card template, launcher box page.

### 8.5 People and corrections — AI (Haiku)
Tests: 1. test_rename_updates_person_when_posted 2. test_undo_restores_when_correction_logged 3. test_merge_needs_csrf
Build: people page, one POST per `pp correct` action.

### 8.6 Review queue — AI (Haiku)
Tests: 1. test_one_item_shown_when_open_items_exist 2. test_no_change_when_no_answer_chosen
Build: review page.

### 8.7 Why tree — AI (Haiku)
Tests: 1. test_tree_shows_provenance_when_fact_has_sources 2. test_no_raw_id_number_in_tree
Build: why page over phase 06 provenance.

### 8.8 Jobs (read-only) — AI (Haiku)
Tests: 1. test_counts_by_stage_and_state_shown 2. test_last_error_text_shown_without_paths
Build: jobs page (counts, last error, free disk).

### 8.9 PIN, reveal, audit — AI
Tests: 1. test_lock_after_five_wrong_pins 2. test_reveal_token_expires_after_five_minutes 3. test_audit_row_written_when_reveal_or_failed_pin 4. test_audit_row_has_no_query_text
Build: `api/pin.py`, reveal routes (documents and `other`), audit writes.

### 8.10 Hard forget — AI
Tests: 1. test_forget_needs_pin_and_typed_word 2. test_dry_run_count_shown_first 3. test_sweep_report_and_backup_warning_shown
Build: forget routes over phase 06 forget.

### 8.11 Launcher — AI
Tests: 1. test_hotkey_read_from_config 2. test_launcher_loads_same_html_as_browser
Build: `launcher/` with `pywebview`, extra `launcher`, fake window behind a Protocol.

### 8.12 Graph view — AI (cut first)
Tests: 1. test_graph_json_has_nodes_and_edges_only_from_tables
Build: explore page; small JS library only if shipped (needs approval).

## Interfaces
Routes: `/` search, `/card`, `/people`, `/review`, `/why/{id}`, `/jobs`, `/thumb/{id}`, `/full/{id}`, `/reveal`, `/forget`. Config: port, page size, PIN limits, hotkey.

## Security notes
Bind `127.0.0.1`. Token, Host, CSRF on every route. No path from a request. OCR text, filenames, and photo content are data, never instructions. Audit rows carry HMAC, count, status only.

## Eval impact
No quality metric. Route and security tests only. UI timings are `not measured` until a real run. Accessibility checked with `web-design-guidelines`.

## Built notes and drift (2026-12-14)
- Why route is `/why/{kind}/{id}`; kinds `answer`, `episode`, `fact`.
- Jobs page: no "last error text" (the `jobs` table has no such column). It shows failed count and max attempts.
- People page: rename, alias, confirm-self, merge (with preview and confirm), place rename. Phase 13 added: undo (`memory/undo.py`; inverse rows for rename, add_alias, assign_face, not_this_person, set_place; merge and split are refused), split, assign, not-this-person and set-place on the page `/people/{id}` (photo thumbnails as pickers; no face-crop route).
- Auth sits in `api/app.py`; PIN check in `api/pin.py`; `pp forget` and the UI share `memory/forget_target.py`. A person forget is not swept (no id string): the page says "Sweep not run".
- Added: `/documents`, `/reveal/end`, `pp launcher`, security headers (CSP, nosniff), `scripts/gen_tokens.py`.
- `POST /card` runs the pipeline, which writes the query log. It was a GET; it became a POST in phase 13, so the CSRF header guards it.
- Real launcher window and hotkey are untested here (integration, needs a desktop). UI timings: `not measured`.

## Done
All criteria green; `ruff`, `mypy src`, and tests shown; tracker updated; owner approves.

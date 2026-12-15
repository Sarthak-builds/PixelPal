# 12 — Onboarding wizard (version 1)
- status: in build 2026-12-14 (grill answers Q1 to Q15 settled; public release is a later decision)
- branch: phase/12-onboarding
- arch: ADR 0015 (UI, auth), ADR 0005 (keys, recovery code), ADR 0022 (design); worker process: no ADR written yet

## Goal
A person with no terminal skills sets up PixelPal by clicking: choose photo folders, choose where data lives, set a PIN, save the recovery code, check models, start indexing, watch progress, finish. The wizard replaces `pp init`, environment variables, `pp scan`, `pp index`, and `pp pin set` for a first run. All pages are in the existing web UI.

## Concepts
- Setup state machine with a persisted step (resume after quit) → `src/pixelpal/setup/state.py`
- Config file as a Settings source (single source of truth) → `src/pixelpal/config.py`
- Recovery-code retype challenge → `src/pixelpal/setup/recovery.py`
- Worker process: pause is kill, resume is restart; the job table holds state → `src/pixelpal/setup/worker.py`
- Gateway: one server shows the wizard until setup is done, then the normal app → `src/pixelpal/api/gateway.py`

## Scope
In: wizard steps 1 to 9 (welcome, folders, data location, PIN, recovery code, models check, start indexing, progress with estimate, done), folder picker, config file, old-key trap, error messages, copy diagnostics, `pp serve` opens the wizard when not set up.
Out: installer, packaging, updater, tray, auto-start, public release, model download (the models step checks files and tells the user what is missing), places reference file, signed builds. Licence facts for these are in `docs/research/onboarding-facts.md`.
Grill decisions (2026-12-14): wizard pages live in the existing web UI. Recovery code shown once with `Cache-Control: no-store`; Next stays locked until 3 random groups are retyped. Indexing runs in a separate worker process only while it runs; Pause stops it, Resume starts it, a crash or reboot acts like Pause. Folder picker is native, opened on click. Settings: `config.toml` in the app data folder, read by `Settings` (environment, then file, then defaults). Data location step checks free space. Time estimate is measured on the first 20 photos per stage; before that only counts show. Never run `init` twice: a key without a database stops and asks. Errors say what happened and give one action; "Copy diagnostics" holds versions, counts, and codes only.

## Acceptance criteria
- Given no database and no key, when `pp serve` starts, then the browser opens the wizard welcome page.
- Given a key but no database, when the wizard starts, then it stops and asks to restore or start fresh, and does not replace the key.
- Given a challenge of 3 random recovery-code groups, when the user types them right, then Next unlocks; when wrong, it stays locked.
- Given a folder choice, when saved, then `config.toml` holds it and `Settings()` reads it; an environment variable still wins.
- Given less free space than the minimum, when a data location is chosen, then a warning shows before Next.
- Given the worker runs, when Pause is pressed, then the process ends and jobs resume at Start.
- Given 20 or more finished photos in a stage, when progress shows, then it shows a time range; before that, counts only.
- Given any wizard response, when scanned, then it holds no recovery code except the one response, no PIN, and no path in the diagnostics.
- Given setup is done, when any page loads, then the wizard no longer shows.

## Tasks (mode `AI`; Haiku sub-agents build the service and page modules, the main agent builds config, init, gateway)
Services (parallel): 12.2 recovery challenge, 12.3 location check, 12.4 models check, 12.5 progress and estimate, 12.6 worker controller, 12.7 folder picker. Core: 12.1 config file source, 12.8 setup state and init with the old-key trap, 12.9 gateway and setup app. Pages (parallel after 12.9): welcome, folders, location, pin, recovery, models, progress, done, diagnostics. Then `pp serve` wiring, code review, tracker.

## Security notes
Wizard routes need the launch token and CSRF. The recovery code is shown once; never in a URL, log, or audit row. The PIN is never echoed. Folder picker returns a path for configuration only; photos are still served by id.

## Eval impact
No quality metric. First real run on 200 to 500 of the owner's photos gives the first real timings (`not measured` until then).

## Done
All criteria green; ruff, mypy, tests shown; owner runs the wizard once on a test folder; tracker updated.

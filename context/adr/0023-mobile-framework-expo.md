---
status: accepted
---
# Mobile framework: Expo (React Native), feature-based

**Decision (owner, 2026-12-14).** The phone app for Android and iOS is built with Expo (React Native, TypeScript strict) using development builds, not Expo Go (native libraries cannot load in Expo Go). Flutter and Kotlin were weighed and not chosen. Mac is out of scope: the Python app is the Mac plan (ADR 0015). Phone libraries are spike-only until a spike result passes: `op-sqlite` (SQLCipher and sqlite-vec; **not verified**, ticket 11.1 decides), `onnxruntime-react-native` (embedder), an ML Kit text-recognition module (OCR; **not verified**). iOS builds need EAS Build (cloud) or a Mac, and an Apple developer account: **not tested here**.

**Architecture rules** (`mobile/`).
- Feature-based: `src/features/<feature>/` holds that feature's screens, hooks, domain code, and tests. A feature exports one public `index.ts`. No feature imports another feature's internals.
- Layers inside a feature, one direction only: `ui` → `hooks` → `domain` → `ports`. `domain` is pure TypeScript with no React and no native modules.
- `src/core/` holds adapters that implement the ports (database, embedder, OCR, clock). Features depend on ports, never on adapters. Adapters are chosen in one place, `src/app/composition.ts`.
- `src/shared/` holds types, generated tokens, and helpers. It imports nothing from `features` or `core`.
- Separation of concerns follows CLAUDE.md §8: no business logic in screens; no SQL in TypeScript files.

**Single source of truth.** Each fact lives in one place and is generated or synced, never copied by hand.
- SQL schema and queries: the repo `sql/` folder. A script syncs them into `mobile/assets/sql/` (generated, git-ignored). A check fails when they drift.
- Design tokens: `context/design.md`, through `scripts/gen_tokens.py` (adds `tokens.ts`).
- Golden data (synthetic DB, expected rows): exported from Python by `scripts/export_mobile_fixtures.py` into `mobile/fixtures/` (generated, git-ignored).
- Constants and thresholds: config files, not literals (CLAUDE.md §9).

**Security.** Same boundaries as ADR 0001 and 0015. The spike uses synthetic data and a fixed test key only. No network calls from the app. No raw ID number is stored. Real photos never go to the phone in the spike.

**Consequences.** The query pipeline (parser, dates, intent rules) is Python. The spike ports only the SQL layer and checks row parity (S7d). A full parser port is not decided here.

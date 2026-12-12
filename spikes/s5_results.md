# S5 results: how far does dateparser alone get?

Run date: 2026-12-13. `dateparser` 1.5.1, Python 3.12. Fixed base: Sunday 2026-12-13 12:00, `Asia/Kolkata`.
Scripts: `s5_dates.py` (baseline: first date found becomes a whole-day range), `test_s5_dates.py` (24-row golden table), `s5_report.py` (the numbers below).
Settings used: `RELATIVE_BASE`, `PREFER_DATES_FROM=past`, `DATE_ORDER=DMY`, `RETURN_TIME_SPAN=True`, languages `["en", "hi"]`.

**The 24 expected answers are my defaults, not yours.** Each one is a product decision (for example "last week" = Monday to Sunday). The owner must review `test_s5_dates.py`, which lists the conventions at the top.

## Result: 12 of 24 pass

| Group | Phrases | Result |
|---|---|---|
| Relative days | "yesterday", "2 days ago" | pass |
| Weekdays | "on Monday", "last Friday", "last Monday", "this Sunday" | pass (this checks the unverified note in `architecture.md` §8 for "on Monday") |
| Explicit dates, day-first | "15 Aug", "15/08/2025", "1/2" | pass |
| Must not guess | "kal", "who was with me at the cafe", "how many photos do I have" | pass (only after limiting the languages, see below) |
| Parts of a day | "last night", "this morning" | **fail** (wrong range: it returns the whole day) |
| Weekends | "last weekend", "this weekend" | **fail** (not understood) |
| Weeks | "last week", "this week" | **fail** (returns one day) |
| Months and years | "in November", "March", "last month", "last year", "November 2025" | **fail** (returns one day) |
| Festivals and holidays | "Christmas" | **fail** (not understood) |

## Findings
- `dateparser` gives the right **day** for exact days, weekdays, relative days and day-first dates. It never gives a **range**. So weekends, weeks, months, years and parts of a day must come from our own rules (ADR 0014 already puts own rules first).
- **False positives:** with automatic language detection, `search_dates` matched the words "me", "do" and "PAN" as dates in ordinary questions ("who was with me at the cafe", "how many photos do I have", "show my PAN card"). Limiting it to `languages=["en", "hi"]` removed all three. The query pipeline must always pass an explicit language list.
- Festival names are not handled. They come from the static festival table (ADR 0014).
- Hinglish "kal" is not parsed, so the resolver correctly returns nothing. A rule for it needs your decision (yesterday or tomorrow?).
- "Diwali" and other festival dates were not tested: their exact dates need a verified source.

## What this does not prove (still open)
- Times of day inside a day ("at 3pm yesterday"), "between 5 and 7", and other time-span phrases.
- Hindi phrases in Devanagari ("कल", "परसों") with the `hi` language.
- Other bases (a Monday, the first of a month, a leap day).
- Lint: `ruff check spikes` passes. mypy not run.

## ADR draft (for the owner to finalise in task 0.7)
Decision for ADR 0014: keep "own rules first, `dateparser` as fallback". Use `dateparser` only for day-level phrases, always with `languages=["en", "hi"]`, `PREFER_DATES_FROM=past`, `DATE_ORDER=DMY` and a fixed `RELATIVE_BASE`. Own rules must cover: weekends, weeks, months, years, parts of a day, and festivals. The 12 failing rows of the golden table are the acceptance target for the phase 07 resolver.

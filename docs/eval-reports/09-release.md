# Phase 09 — Evaluation release summary

What exists: `uv run pp eval --tier 2` (CI smoke, 13.6 s, 7 gates), `--tier 3` (owner, full), 8 question categories with at least 100 questions each, arms A0 to A5, a 95% bootstrap comparison, a hypotheses file committed before the run, scale and safety scripts.

Result on synthetic data ([09-evaluation.md](09-evaluation.md)): the episode layer answers count and when-last questions and the vector arm cannot, so H3 and H4 hold. This shows the layer works. It is not a close contest. H2, H5, H6 fail, for reasons listed there. Nothing is measured on real data.

Open follow-ups: abstention gap (H5), a query answerer for before/after and state facts (temporal_order, knowledge_update), a better split for temporal_order, owner runs of tier 3 and 50k/100k scale, a tier-2 CI job (needs the owner's yes to edit `.github/workflows/ci.yml`).

No tag, no README: a later decision after your real runs.

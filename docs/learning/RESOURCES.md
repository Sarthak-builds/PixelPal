# PixelPal Memory Layer Resources

## Knowledge

- [Paper: "Zep: A Temporal Knowledge Graph Architecture for Agent Memory" (Rasmussen et al., arXiv 2501.13956)](https://arxiv.org/abs/2501.13956)
  Source of the two-timeline fact model (event time and ingestion time) and of non-destructive fact invalidation. Use for: bi-temporal facts, fact closure, ADR 0013. Note: it is about LLM-built graphs; PixelPal takes only the temporal model.
- [Article: "Bitemporal History" by Martin Fowler](https://www.martinfowler.com/articles/bitemporal-history.html)
  Explains actual history (valid time) and record history (transaction time), and why record history is append-only. Use for: `valid_from`/`valid_to` versus `recorded_at`/`expired_at`.
- [Article: "Temporal Patterns" by Martin Fowler](https://martinfowler.com/eaaDev/timeNarrative.html)
  Payroll example that shows the two time axes. Use for: worked examples of retroactive changes.
- [Article: "Event Sourcing" by Martin Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
  Describes "Complete Rebuild": state is discarded and rebuilt from a log. Use for: the idea behind rebuildable derived data. PixelPal is not event sourced; only the rebuild idea applies.
- [Report: "PhotoTOC: Automatic Clustering for Browsing Personal Photographs" (Platt et al., MSR-TR-2002-17)](https://microsoft.com/en-us/research/wp-content/uploads/2002/02/tr-2002-17.pdf)
  The adaptive time-gap rule on log-scaled gaps. Use for: episode segmentation (phase 05).
- [Docs: Immich facial recognition](https://docs.immich.app/features/facial-recognition) and [tuning guide](https://docs.immich.app/guides/better-facial-clusters)
  A shipping product with incremental core-point face clustering. Use for: face assignment (phase 03).
- [Docs: SQLite pragma `secure_delete`](https://www.sqlite.org/pragma.html) and [FTS5](https://sqlite.org/fts5.html)
  Deletion behaviour and shadow tables. Use for: hard forget (phase 06).
- Project: `context/architecture.md` §4 and §7, `context/adr/0011` to `0013`, `context/glossary.md`
  The design we are learning. Always the first source for what PixelPal does.

## Wisdom (Communities)

None chosen yet. Ask the owner before adding any.

## Gaps

- No verified source for Apple's "canonical exemplars" detail (research file marks it not verified).
- No verified source for how HydraDB or Mem0 build their memory graphs.
- No benchmark for face merge rate targets (the 1% target has no source).

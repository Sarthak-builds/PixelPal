---
status: accepted
---
# Facts, provenance, and hard forget: build decisions

Decided in the phase 06 grill and build (2026-12-13). They refine ADR 0013 and ADR 0012.

**Derivations.** One `derivations` row per step run, keyed by `(process, version, input_hash)`. A run on unchanged input writes nothing. `lineage` links each output to its inputs; it is the only evidence table. `fact_evidence` is dropped. Facts link straight to photo hashes, so `explain` and the forget closure need one hop.

**Predicates.** The registry is typed code (`memory/predicates.py`), not a table. Predicates: `companion_of`, `visits`, `home_area`, `holds_*`, `relation_to_self`, `lives_in`. A fact is committed only when its predicate is known, support and confidence pass the gate (confidence ≥ 0.5). `vec_txt_fact` is built in phase 07, with its reader.

**Support.** `support_count` is the recomputed total. A re-upsert of the same `fact_key` sets it to the larger of the old and new total and extends `valid_to`. It is not a sum: each fact step recomputes all its evidence.

**Corrections.** `reject_fact` blocks the triple `(subject, predicate, object)`, not the day bucket. `confirm_fact` and a newer owner statement (`state_fact`) lift the block. The newest owner answer in the log decides, so replay in id order is safe. `retract_fact` ends world time and works on `user` facts only. A derived fact comes back at the next run, so it needs `reject_fact`.

**Consolidation.** The people, episodes, and places pass stays one atomic step (a failure rolls back the whole pass). Each fact step then runs in its own transaction. The run stops at the first failed step; earlier steps stay. The original error is re-raised with the step name.

**Hard forget.** Closure over `lineage`: every derived fact that depends on the photo, directly or through an episode, is deleted, together with the episodes, trip links, and `episode_people` rows that held it. The next consolidation builds them again from the photos that stay. Rows that name the photo or its faces are deleted, `corrections` rows too: the append-only trigger is dropped and restored inside the forget transaction. A person forget deletes the person, everyone merged into it, their faces, and facts about them, and keeps the photos. A document forget forgets each of its photos, the entity, and its number HMAC. After the transaction, `VACUUM` and a WAL checkpoint (truncate) run as their own writer jobs.

**Tombstones.** `deletions` holds keyed HMACs, never values: `photo` (the file bytes cannot be ingested again), `faces` (the `faces` stage stores no face of that photo), `document` of `(doc_type, number_hmac)` (the `docs` stage makes no entity for that number; the photo is still found and blurred). The code sits in `db/tombstones.py` because ingest reads it (`ingest → db`). Stages and the scanner read the HMAC key only when a tombstone exists, so tests and fresh databases never touch the keyring.

**Audit.** Every forget writes one `audit_log` row (event `forget`, route `forget:<kind>`, keyed HMAC of the target). `pp forget` asks first, prints counts only, and warns about older backups.

**Sweep.** `physical_sweep` scans every table, shadow tables included, for needles. The one dynamic `SELECT` comes from `sqlite_master` names, never from a request. The file is encrypted, so the sweep reads through SQL; the WAL is cut to zero by the checkpoint.

**Metrics.** Provenance coverage (derived facts with a lineage path to a photo) must be 100%; `pp doctor` fails otherwise. Fact precision and junk rate are measured on the synthetic gallery only. Real values stay `not measured`.

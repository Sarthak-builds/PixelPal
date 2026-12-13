---
status: accepted
---
# Query pipeline: build decisions

Decided in the phase 07 grill (2026-12-13). They refine ADR 0014.

**Dependencies.** `dateparser` and `rapidfuzz` are added (approved in ADR 0014). No Syrupy: the 100 golden query plans are plain JSON files compared by normal asserts.

**Time.** The S5 golden table is the contract: weeks run Monday to Sunday, the past is preferred, night is 20:00 to 05:00, dates are day-first. The home time zone is the confirmed home's zone, else `Asia/Kolkata` (ADR 0018). Only the first time phrase counts, and ranges ("from March to May") are not built. An unresolved phrase gives no filter and a chip that says so. Festival dates come from a sourced static table (Diwali, Holi, Eid al-Fitr, Dussehra, Raksha Bandhan, Ganesh Chaturthi; 2018 to 2030; window ±2 days); every row cites its source and is not verified by the owner yet.

**Slots.** Gazetteers are built per query from the DB with no cache: people and aliases, places and localities, document types (with common Hinglish spellings), and relation words that map to the person with a `relation_to_self` fact.

**Answers.** English templates only; Hinglish queries are accepted. `find_document` gives ids (blurred), type, and masked number, never the original. An `answers` table stores the episode, fact, and photo ids each answer used; its id is the `provenance_id`, and `pp explain answer <id>` reads it.

**Log.** `query_log` stores a keyed HMAC of the normalized query, the intent, slot ids, per-stage timings, and the result count. It never stores the query text.

**Sessions.** One implicit session per database. A query with a slot and no intent inherits the last intent if the last query is under 30 minutes old; `pp ask --new` ignores it. Session rows hold slots and result ids only and are purged after 7 days. Phase 08 adds session ids for the web UI.

**Fact search.** `vec_txt_fact` is built by a pass at the end of `pp index`, after consolidation, and embeds only facts whose template text changed (text hash). Consolidation stays free of models. The text holds people and place names (data, local, encrypted), document types, and counts; it never holds a document number, not even masked. This refines the first grill answer (ids only): ids alone would match no question. Fact search runs before `out_of_scope`.

**Intent centroids.** They are built once per process (`IntentModels`), when the first query needs them; a rule match never builds them. Rules cover who/where/how many/timeline/about phrasings and Hinglish spellings of the document words.

**Calibration.** The agent generates the 50 + 50 template calibration queries. Thresholds are start values. The owner's 20 queries and real latency stay `not measured`.

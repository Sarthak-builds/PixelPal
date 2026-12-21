# PixelPal — Glossary

Domain terms only. Use these words in code, tests, docs, and chat.

## Memory

**Observation**:
Typed output of a perception stage for one photo. A pure function of file bytes, model id, and parameters. Lives in layer L0.
_Avoid_: raw data, feature

**Entity**:
A person, place, document, or the self. Built from observations.
_Avoid_: object, node

**Episode**:
A run of camera photos that belong to one real-world event, found by the segmenter.
_Avoid_: event, album, session

**Trip**:
A group of episodes far from home and close in time.

**Place**:
A named spot a photo was taken at: a POI or an area. A derived place row exists only after 2 episodes there; a place the owner names is always kept.
_Avoid_: location, venue

**POI**:
A point of interest from the reference file, such as a cafe or a gym. Matched to a photo by distance (ADR 0018).

**Locality**:
A named populated area from GeoNames, such as a town. A photo with a locality but no POI gets the locality only.

**Reference file**:
The read-only, unencrypted file of localities and POIs built once from public dumps. It holds no personal data and is not the user database (ADR 0006, 0018).

**Home proposal**:
The cluster where the owner spent most nights, offered as a review card. Nothing uses it until the owner confirms it.
_Avoid_: home fact

**Fact**:
A claim with two timelines: when it was true in the world, and when the system recorded it. Never edited in place.
_Avoid_: memory, belief

**Predicate**:
A named kind of fact with a fixed cardinality and a gate. Listed in the predicate registry.

**Trust tier**:
Label on every row: `user`, `deterministic`, `model`, or `llm_generated`. Extractors read only the first three.

**Derivation**:
One recorded run of a process that writes rows. Holds process, version, parameters, and input hash.

**Lineage**:
Edges from each output row to the input rows it came from.

**Provenance**:
The list of episode, fact, and photo ids behind one answer.

**Consolidation**:
The pass that recomputes people, episodes, and facts. It runs at the end of `pp index` or with `pp consolidate`.

**Derived data**:
Any row built from observations by rules (layers L1 to L4). It can be thrown away and rebuilt.

**Rebuild**:
Drop derived tables, make them again from observations, then replay corrections.

**Time source**:
How a photo's time was found. One of `exif_offset`, `exif_gps`, `exif_home_tz`, `filename`, `mtime` (confidence 1.0, 0.9, 0.8, 0.6 or 0.4, 0.2). Stored with the confidence.

**Graph search**:
Search over the memory graph in SQL: neighbourhood expansion from an entity, and fact search over embedded fact text.

**Job**:
One unit of work: one photo, one stage, one model version. States: pending, running, done, failed. A job gives up after 3 attempts. A killed run leaves a `running` job that is reset after 10 minutes.

**Thumbnail**:
A 256 px JPEG stored in the encrypted database. It is made from pixels only, so it holds no EXIF and no GPS.

**OCR gate**:
One text-box detector pass. Text recognition runs only when the detector finds enough boxes (`ocr_min_boxes`).

**Hybrid search**:
Text search (FTS5) and image and text vector search, combined with reciprocal rank fusion (RRF, k = 60) after the hard filters are applied.

## People and corrections

**Person**:
A cluster of faces with an identity, named or not.
_Avoid_: user, contact

**Self**:
The person who owns the gallery.

**Exemplar**:
One of up to 20 diverse, high-quality faces that represent a person.

**Core point**:
A face with at least three close matches. It can start a new person.

**Hidden person**:
A new person who has fewer than three faces. It becomes visible at three faces.

**Correction**:
A user action stored as a replayable row. It survives every re-run.
_Avoid_: edit, override

**Undo**:
A new correction row that says the opposite of an earlier one (rename back, drop an alias, unassign a face, lift a block, clear a place). It deletes nothing. Merge and split have no undo in v1.
_Avoid_: delete a correction

**Review queue**:
Low-confidence items shown to the user as yes/no cards.

**Review item**:
One card in the review queue: a merge proposal, a low-margin face, or a self proposal. Nothing is applied without the user's answer.

**Tombstone**:
A marker left when a person is merged. It redirects old references. After a hard forget, a keyed-HMAC tombstone blocks the same file from being ingested again.

## Documents and privacy

**Document**:
An ID card or similar paper found in a photo, such as Aadhaar, PAN, passport, or licence.
_Avoid_: file, scan

**Masking**:
Replacing an ID number with its masked form before any write.

**Sensitive tier**:
Data that needs a PIN reveal: document text and document images. A photo with a document detection belongs to it. Its thumbnail is blurred and the sharp one is not kept.

**ID detection**:
One ID number found in OCR text: its kind, the masked number, and the keyed HMAC. The raw number is never stored.

**Number HMAC**:
A keyed HMAC of an ID number. The key lives in a second keyring entry. It lets two photos of one document share one entity without storing the number.

**Reveal**:
Opening the original of a document after a correct PIN. Every reveal and every failed try is written to the audit log.

**Audit log**:
An append-only table. It holds reveals, failed PIN tries, and PIN changes. It never holds query text, photo content, or names.

**Migration**:
A numbered SQL file (`sql/schema/NNNN_name.sql`) that changes the schema one step. It is applied once, in order, and never edited afterwards.

**Key store**:
Where the database key lives: the OS keyring. Tests use a fake one.

**Recovery code**:
The database key written in groups of base32 letters. `pp init` shows it once, and nothing stores it.

**Hard forget**:
Deletion of a target and everything derived from it, with a physical check.
_Avoid_: delete, purge

**Retract**:
Closing a fact in record time. The row stays.

## Query

**Intent**:
The kind of question. Each intent has one fixed SQL file.

**Slot**:
A value found in the question: person, place, place category, document type, or time range.

**Launcher**:
The small floating window opened by a global hotkey. It sends a question to the local API and shows the answer card.

**Chip**:
A removable tag that shows how PixelPal parsed the question.

**Plan**:
The SQL file and parameters chosen for one question.

**Planner**:
The optional LLM that turns a question into a plan. It never writes SQL.

## Evaluation

**Synthetic gallery**:
A generated gallery with exact ground truth.

**Ground truth**:
The true answer for each generated photo, written to `ground_truth.jsonl`. Metrics compare the memory layer against it.

**Arm**:
One configuration in the ablation study, A0 to A5 and B1 to B2.

**Gate**:
A measured target that must hold before a phase is done.

**Spike**:
A short test that answers one unverified risk and ends in an ADR.

**Derivation**:
One run of one step, recorded once per `(process, version, input_hash)`. A run on unchanged input writes nothing.

**Lineage**:
The link from a derived row to the rows it came from. `explain` walks it down to photo hashes.

**Fact**:
A statement with two timelines: when it was true (`valid_from`, `valid_to`) and when we knew it (`recorded_at`, `expired_at`). Never edited in place.

**Predicate**:
The kind of a fact (`visits`, `holds_aadhaar`). Its registry entry sets cardinality and the support gate.

**Tombstone**:
A keyed HMAC row in `deletions` that stops a forgotten photo, face set, or document number from coming back.

**Closure**:
Everything that depends on a photo, found by walking `lineage` upward. A hard forget deletes it.

**Hard forget**:
Deletion of a photo, person, or document, with tombstone, audit row, compaction, and a physical sweep.

**Retract / reject**:
Retract ends a fact the owner stated. Reject says a derived fact is false and blocks its triple.

**Intent**:
The kind of question a query asks (`who_with`, `count_events`, `find_photos` ...). One fixed SQL file per intent; `out_of_scope` has none.

**Slot**:
A part of a query that names something in the DB: a person, a place, a document type, or a time range. Found by fuzzy match against a gazetteer built per query.

**Chip**:
A removable echo of one parsed slot in an answer. A tap removes it for this query only.

**Golden plan**:
The expected parse of one query (text, time, slots, intent) in a JSON file. 100 of them lock the pipeline.

**Provenance id**:
The id of a stored answer. `pp explain answer <id>` lists the episodes, facts, and photos the answer used.

**Launch token**:
A one-time secret in the URL that `pp serve` opens. The server swaps it for a session cookie. It works once.

**Reveal token**:
A session flag, held in memory only, that lets sensitive photos show sharp for 5 minutes after a correct PIN. It is per session, not per photo.

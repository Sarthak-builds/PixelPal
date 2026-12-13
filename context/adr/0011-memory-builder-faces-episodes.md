---
status: accepted
---
# Memory builder: faces to people, episodes

**Face quality.** Quality is computed from the YuNet score and the face size only. No new model. The formula and the 0.5 threshold live in config. Blur detection is added only if the 200-face calibration shows a need.

**Face assignment** (`architecture.md` §7.1). KNN with `k = min_faces = 3`. Each candidate person is scored by the best cosine match to their exemplars (up to 20 diverse faces). Confidence is best score minus second-best score. A new person starts hidden and becomes visible after 3 faces. Faces that fit nowhere are deferred and retried. `assign_source='user'` faces are never moved by a re-cluster. All numbers are start values in config. Mode: `You-test`.

**No auto-merge.** Merge proposals and low-margin assignments go to a review queue as yes/no cards. Only the owner merges. This protects the face merge rate metric (< 1%).

**Self.** PixelPal proposes "self" (largest cluster, or the person in selfie-like photos). The owner confirms once. Until then no query uses "me".

**Consolidation trigger.** Consolidation runs at the end of `pp index` and with a manual `pp consolidate`. No scheduler, no idle or power detection in the MVP (ADR 0010 has no daemon).

**Episodes.** Only camera photos form episodes: EXIF camera make or model is present, and `time_source` is one of the first three steps of ADR 0008. Screenshots, WhatsApp images, and photos timed only by filename or mtime stay out of episodes but remain searchable.

**Segmenter** (§7.2). Build steps 1 to 4 first: time sort, PhotoTOC gap rule, GPS jump split, same-place merge. Step 5 (content sub-split) is dropped if F1 ≥ 0.85 holds without it. Step 6 (trips) goes to the phase 05 grill. All numbers are start values in config. Mode: `You-test`.

**Re-segmentation.** Full re-segmentation of all camera photos at each consolidation. Episode ids stay stable by photo-set Jaccard ≥ 0.5. An incremental tail version is built only if a measurement shows the full run is slow.

**Ground truth.** Episode F1 and `who_with` are measured on a synthetic gallery of injected L0 observations (fake EXIF, GPS, and face vectors; see ADR 0016). The face merge rate is measured on the owner's labelled set of about 200 faces, kept outside the repo. Real faces never enter tests.

**Deferred.** Home detection, trips, and POI matching are decided in ADR 0018 (work detection dropped). Document entities (`number_hmac`) go to the phase 04 grill.

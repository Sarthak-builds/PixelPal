---
status: accepted
---
# Places, home, and trips

**Local only.** Place lookup uses a read-only reference file (GeoNames localities, OSM POIs; ADR 0006) and a k-d tree. No network call, no map tiles (ADR 0015). The owner builds the file once with a script. The reference file is not the user database: it is a separate, unencrypted, read-only file with public data only, and `db/reference.py` is the only code that opens it. The repo holds only a small fake fixture. New dependency: `scipy` (owner approval needed).

**GPS.** The `exif` stage stores latitude, longitude, camera make, and camera model. Exact points live in the encrypted DB only. They never appear in logs, CLI output, or test output. A photo with no GPS has no place, except through the `set_place` correction. No place guessing from image content.

**Place choice.** `place_candidates` (L0) keeps the top 3 POIs within 100 m, scored `exp(-d/40m)`. The top POI becomes the place when its score is ≥ 0.3 and it leads the second by ≥ 0.1. Otherwise the photo gets the locality only. A `places` row (L1) exists only after ≥ 2 episodes at the place, or when the owner names it. All numbers are start values in config.

**Same place (segmenter step 4).** Two adjacent segments count as the same place when they share a `places` entity, or a locality, or their GPS points are within 200 m. A missing GPS on one side means no merge.

**Home.** DBSCAN (about 200 m, own code over the k-d tree) on geotagged camera photos. Home is the cluster with the most distinct local nights (20:00–05:00), with ≥ 5 days. It is a proposal: a review card that the owner answers. Until yes, no query uses it, trips do not form, and the home time zone stays `Asia/Kolkata`. Same pattern as "self" (ADR 0011).

**Work is dropped.** No MVP intent needs `work_place`. The owner can set a place by hand with `set_place`.

**Trips.** A trip is a run of episodes more than 75 km (haversine) from the confirmed home, with gaps ≤ 2 days, and with ≥ 2 episodes or ≥ 1 day. Titles are templates. No confirmed home means no trips.

**Facts.** Phase 05 writes no facts. Phase 06 derives `visits` and `home_area` from episode and place rows and from the home correction row.

**Metrics.** Boundary F1 at ±15 min (target ≥ 0.85) and place top-1 are measured on a synthetic gallery (ADR 0016). Real cafe coverage is `not measured`. Step 5 of the segmenter is built only if F1 < 0.85.

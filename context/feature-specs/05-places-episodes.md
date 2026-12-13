# 05 — Places and episodes
- status: done on branch (owner review pending)
- branch: phase/05-places-episodes
- arch: architecture.md §6 (places), §7.2 (episodes), §7.3 (entities), §7.8 (corrections), §8 (stages)
- adr: 0006 (reference data), 0008 (time), 0011 (episodes), 0013 (corrections), 0015 (no egress), 0016 (eval), 0018 (places, home, trips)

## Goal
Read GPS and camera data from EXIF, match each geotagged photo to a place with local reference data, group camera photos into episodes, propose the owner's home, and group far-away episodes into trips. The owner checks results with `pp places` and `pp episodes`.

## Concepts
- Adaptive gap rule for event boundaries (PhotoTOC TR-2002-17) → `memory/episodes.py`
- Distance-decay place score `exp(-d/40m)`, top-1 with a lead margin → `perception/places.py`
- Nearest-neighbour search with a k-d tree (`cKDTree`) → `perception/places.py`
- Density clustering (DBSCAN idea) for home → `memory/home.py`
- Great-circle (haversine) distance → `perception/geo.py`
- Stable ids by photo-set Jaccard → `memory/episodes.py`

## Scope
In: GPS and camera columns, reference-data build script, `places` stage, `place_candidates`, `places`, `episodes`, `episode_photos`, `episode_people`, `trips`, home proposal and review card, `set_place` and `rename_place` corrections, `pp places`, `pp episodes`, synthetic gallery, Boundary F1.
Out: work place (dropped, ADR 0018), facts `visits` and `home_area` (phase 06), episode step 5 (only if F1 < 0.85, see Eval impact), place guessing from image content, any network lookup, map UI (phase 08), queries on episodes (phase 07).
Grill decisions (2026-12-13): two waves. A photo with no GPS has no place, except through `set_place`. Exact coordinates stay in the encrypted DB only. All lookup is local. A `places` row exists only with ≥ 2 episodes or a user name. Home is a proposal the owner confirms; with no confirmed home there are no trips and the time zone stays `Asia/Kolkata`. Phase 05 writes no facts.

## Acceptance criteria
- Given a JPEG with GPS and camera tags, when `exif` runs, then latitude, longitude, make, and model are stored, and the stage version changed so old photos re-queue.
- Given a point 20 m from a fake cafe and 90 m from a fake gym, when `places` runs, then the cafe is the place and `place_candidates` holds both, best first.
- Given two POIs with a score lead under 0.1, when `places` runs, then the photo gets the locality only.
- Given a photo with no GPS, when `places` runs, then it has no place and no error.
- Given camera photos with a 3 h gap, when segmented, then two episodes exist; screenshots and filename-timed photos are in no episode.
- Given a synthetic gallery with known boundaries, when segmented, then Boundary F1 at ±15 min is recorded (target ≥ 0.85).
- Given a re-run after 10 new photos, when consolidated, then episodes with Jaccard ≥ 0.5 keep their ids.
- Given geotagged photos with 6 distinct nights at one 200 m cluster, when home runs, then one open review card proposes it, and nothing uses it before the owner answers yes.
- Given a confirmed home and episodes 120 km away on 2 days in a row, when trips run, then one trip exists with a template title.
- Given no confirmed home, when trips run, then no trip exists.
- Given `pp correct set-place` on a photo, when consolidation runs again, then the user place stays and replays in id order.
- Given any log output of a full run, when swept, then no coordinate appears.
- Given `pp places` and `pp episodes`, when run, then output has counts and ids and no coordinates.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order: wave A = 5.1 to 5.6. Wave B = 5.7 to 5.9, after wave A is measured on the synthetic gallery. 5.4 can run beside 5.1 to 5.3. Sub-agent rules as in phase 04. Owner decision 2026-12-13: all phase 05 tickets are mode `AI`; the AI writes tests and code. Pure cores (5.3 scoring, 5.5 segmenter, 5.7 home, 5.8 trips) start first as pure functions with their own input types and config models; DB tables, stages, and wiring follow after 5.1 and 5.2 merge. Push, PR, and `scipy` need the owner's yes. No real photos. Venvs and caches on D:.
Migrations (numbers after the highest applied; 0013 and 0015 belong to phase 04): `0016` photo geo columns (5.1); `0017` `places`, `place_candidates` (5.3); `0018` `episodes`, `episode_photos`, `episode_people` (5.5); `0019` `trips` (5.8).

### 5.1 GPS and camera extraction — AI
Tests: 1. test_gps_read_when_exif_has_gps 2. test_no_gps_stored_when_tags_missing 3. test_exif_stage_requeues_when_version_changes
Build: `geo_tags.py` (lat, lon, make, model), migration 0016, exif `model_id` bump.

### 5.2 Reference data and reverse lookup — AI
Tests: 1. test_nearest_locality_returned_when_point_inside_radius 2. test_poi_query_returns_sorted_by_distance_when_several_pois_are_near 3. test_lookup_makes_no_network_call_when_socket_is_blocked
Build: `scripts/build_reference.py` (GeoNames dump + OSM extract → read-only file, ADR 0006), `perception/geo.py`, `perception/places.py` lookup with `cKDTree`, `db/reference.py` (reads the file), fake fixture. Needs `scipy` approval.

### 5.3 Place scoring and `places` stage — AI
Tests: 1. test_score_decays_with_distance_when_candidate_is_farther 2. test_top_poi_wins_when_score_and_lead_pass 3. test_locality_only_when_lead_too_small 4. test_no_place_when_no_gps 5. test_place_row_created_only_after_two_episodes_when_not_user_named
Build: `PlaceStage`, `place_candidates`, `memory/places_fuse.py`, migration 0017. Start values in config: radius 100 m, scale 40 m, score 0.3, lead 0.1.

### 5.4 Synthetic gallery generator — AI
Tests: 1. test_generator_is_deterministic_when_seed_fixed 2. test_boundaries_match_the_plan 3. test_poi_truth_is_known
Build: `eval/generator/gallery.py` (fake time, GPS, camera flag, face ids, known boundaries and POIs), `eval/metrics/episodes.py` (Boundary F1).

### 5.5 Episode segmenter, steps 1 to 4 — AI
Tests: 1. test_screenshot_excluded_from_episodes_when_photo_is_a_screenshot 2. test_gap_rule_splits_when_gap_far_above_local_mean 3. test_never_split_when_gap_is_under_five_minutes 4. test_always_split_when_gap_is_over_six_hours 5. test_split_when_gps_jump_over_1_5_km 6. test_adjacent_segments_merged_when_same_place_and_gap_under_two_hours 7. test_no_merge_when_one_side_has_no_gps 8. test_episode_id_kept_when_jaccard_at_least_half 9. test_no_merge_when_gps_jump_split_and_only_locality_shared_when_under_two_hours
Build: `memory/episodes.py`, migration 0018, `episode_people` from face assignments, Boundary F1 run on the synthetic gallery.

### 5.6 Commands and consolidation wiring — AI
Tests: 1. test_places_lists_counts_without_coordinates_when_places_exist 2. test_episodes_lists_ids_and_counts_when_episodes_exist 3. test_resegment_is_idempotent_when_run_twice
Build: `pp places`, `pp episodes [--limit N]`, `places` job stage in `pp index`, re-segment step in `pp consolidate`. Update the Commands section of CLAUDE.md.

### 5.7 Home detection and review card — AI
Tests: 1. test_home_is_cluster_with_most_distinct_nights_when_two_clusters_compete 2. test_no_home_when_under_five_days 3. test_review_card_opened_once_when_home_found 4. test_home_unused_when_not_confirmed
Build: `memory/home.py` (own DBSCAN over a grid pre-filter, no new dependency), review item kind `home`, confirm or reject as `corrections` rows.

### 5.8 Trips — AI
Tests: 1. test_trip_formed_when_far_from_home_and_close_in_time 2. test_no_trip_when_home_is_not_confirmed 3. test_trip_needs_two_episodes_or_one_day_when_far_from_home 4. test_trip_title_from_template_when_trip_is_built
Build: `memory/trips.py` (pure grouping), `memory/trips_persist.py` (consolidate step), migration 0019.

### 5.9 Place corrections — AI
Tests: 1. test_set_place_survives_when_places_are_rebuilt 2. test_rename_place_keeps_id_when_place_is_renamed 3. test_corrections_replay_in_id_order_when_places_are_rebuilt
Build: `set_place`, `rename_place` in `memory/corrections.py`, `pp correct set-place|rename-place`.

## Interfaces
`lookup_places(point, reference) -> list[PlaceCandidate]`; `choose_place(candidates, config) -> PlaceChoice | None`; `segment(photos, config) -> list[EpisodeDraft]`; `propose_home(points, config) -> HomeProposal | None`; `group_trips(episodes, home, config) -> list[TripDraft]`.

## Security notes
Exact coordinates exist only in the encrypted DB. No log, CLI line, or test output shows one. The reference file holds no personal data. No network call in any place code. OCR text and filenames stay data, never instructions.

## Eval impact
First episode Boundary F1 (synthetic) and a place top-1 metric (synthetic). Real cafe coverage and real-gallery results are `not measured` until the owner's run. If F1 < 0.85, add one ticket for step 5 (content sub-split) and re-measure.

## Done
- [ ] Criteria pass, CI green
- [ ] Coverage gate met
- [ ] Tracker updated

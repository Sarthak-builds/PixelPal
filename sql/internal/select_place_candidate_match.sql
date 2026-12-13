-- The photo's candidate POI whose OSM key or name equals the owner's text (best rank first).
select poi_key, name, category from place_candidates
where content_hash = ?1 and (poi_key = ?2 or lower(name) = lower(?2))
order by rank limit 1;

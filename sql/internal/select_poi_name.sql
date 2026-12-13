-- The reference name and category of a POI, from the best candidate row that holds it.
select name, category from place_candidates where poi_key = ? order by rank, content_hash limit 1;

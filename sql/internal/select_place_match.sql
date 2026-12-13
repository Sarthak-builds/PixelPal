-- An existing place whose OSM key or name equals the owner's text.
select id, kind, poi_key, name, category from places
where poi_key = ?1 or lower(name) = lower(?1) order by id limit 1;

-- The owner's place for a photo replaces the derived row. The locality stays what was derived.
insert into photo_places (content_hash, poi_key, locality, score, place_id, source)
select ?1, p.poi_key, coalesce((select locality from photo_places where content_hash = ?1),
    p.locality), 1.0, p.id, 'user' from places p where p.id = ?2
on conflict (content_hash) do update set poi_key = excluded.poi_key,
    locality = excluded.locality, score = excluded.score, place_id = excluded.place_id,
    source = 'user';

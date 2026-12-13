-- Photos with a locality-only place (no POI), and photos with no place row at all.
select
    (select count(*) from photo_places where poi_key is null and locality is not null),
    (select count(*) from photos p
      where not exists (select 1 from photo_places pp where pp.content_hash = p.content_hash));

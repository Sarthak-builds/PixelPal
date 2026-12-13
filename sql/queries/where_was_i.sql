-- version: 1
-- where_was_i: places of matching episodes, most episodes first.
-- Filters: :person_id, :place_id, :start (inclusive), :end (exclusive); null means no filter.
-- An episode matches when it overlaps the range. Its place is the place with most photos.
with episode_place as (
    select episode_id, place_id
    from (
        select ep.episode_id, pp.place_id,
               row_number() over (
                   partition by ep.episode_id order by count(*) desc, pp.place_id
               ) as rank
        from episode_photos ep
        join photo_places pp on pp.content_hash = ep.content_hash
        where pp.place_id is not null
        group by ep.episode_id, pp.place_id
    )
    where rank = 1
),
matched as (
    select e.id, e.start_utc, e.end_utc, e.photo_count, ep.place_id
    from episodes e
    left join episode_place ep on ep.episode_id = e.id
    where (:person_id is null or exists (
              select 1 from episode_people p
              where p.episode_id = e.id and p.person_id = :person_id))
      and (:place_id is null or ep.place_id = :place_id)
      and (:start is null or e.end_utc >= :start)
      and (:end is null or e.start_utc < :end)
)

select pl.id as place_id, pl.name as place_name, pl.locality, count(*) as episodes
from matched m
join places pl on pl.id = m.place_id
group by pl.id, pl.name, pl.locality
order by episodes desc, pl.id;

-- find_photos, step 1: hard filters (ADR 0014, 0024). Returns the candidate set. The image
-- ranking (find_photos_rrf_*_img.sql) searches inside this set only; the filter runs before ranking.
-- taken_at_utc is UTC ISO text, so text comparison is time comparison. Photos with no time
-- are dropped as soon as any time filter is set. :start is inclusive, :end is exclusive.
select content_hash
from photos
where (:year is null or cast(strftime('%Y', taken_at_utc) as integer) = :year)
  and (:start is null or taken_at_utc >= :start)
  and (:end is null or taken_at_utc < :end)
  and (:taken_from is null or taken_at_utc >= :taken_from)
  and (:taken_to is null or taken_at_utc < :taken_to)
  and (:person_count = 0 or (
      select count(distinct fa.person_id)
      from face_assignments fa
      where fa.content_hash = photos.content_hash
        and fa.person_id in (select value from json_each(:person_ids))
  ) = :person_count)
  and (json_array_length(:place_ids) = 0 or exists (
      select 1 from photo_places pp
      where pp.content_hash = photos.content_hash
        and pp.place_id in (select value from json_each(:place_ids))
  ))
order by content_hash;

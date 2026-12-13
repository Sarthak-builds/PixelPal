-- find_photos, step 1: hard filters (ADR 0014). Returns the candidate set. Every retriever
-- (find_photos_rrf_*.sql) searches inside this set only; the filter runs before any ranking.
-- taken_at_utc is UTC ISO text, so text comparison is time comparison. Photos with no time
-- are dropped as soon as any time filter is set. :start is inclusive, :end is exclusive.
select content_hash
from photos
where (:year is null or cast(strftime('%Y', taken_at_utc) as integer) = :year)
  and (:start is null or taken_at_utc >= :start)
  and (:end is null or taken_at_utc < :end)
order by content_hash;

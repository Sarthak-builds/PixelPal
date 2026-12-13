-- Places and localities for slot extraction (ADR 0020). Null and empty values are skipped.
select id, name as label
from places
where trim(name) <> ''
union all
select id, locality as label
from places
where locality is not null and trim(locality) <> ''

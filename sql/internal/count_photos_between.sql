-- Photos taken in [:start, :end) (UTC text): used to offer a neighbouring day when a day is empty.
select count(*) from photos where taken_at_utc >= :start and taken_at_utc < :end;

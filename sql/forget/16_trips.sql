delete from trips where id not in (select trip_id from trip_episodes);

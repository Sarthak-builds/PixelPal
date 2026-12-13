-- Year of the photo time for the vec0 year filter. 0 means unknown (vec0 metadata has no NULL).
select coalesce(cast(strftime('%Y', taken_at_utc) as integer), 0) from photos
where content_hash = ?;

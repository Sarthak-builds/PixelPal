-- Photos of the episodes in :eps (a JSON list of ids): the evidence a fact links to.
select distinct content_hash from episode_photos
where episode_id in (select value from json_each(:eps))
order by content_hash;

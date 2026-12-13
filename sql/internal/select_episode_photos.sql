-- (episode_id, content_hash) of every stored episode photo.
select episode_id, content_hash from episode_photos order by episode_id, position;

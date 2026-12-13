-- Runs after 17: the episode ids come from this table.
delete from episode_photos where content_hash = :h;

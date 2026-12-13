delete from episodes where id in (
    select episode_id from episode_photos where content_hash = :h);

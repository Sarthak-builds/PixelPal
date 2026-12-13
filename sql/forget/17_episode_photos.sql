delete from episode_photos where episode_id in (select value from json_each(:eps));

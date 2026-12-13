delete from trip_episodes where episode_id in (select value from json_each(:eps));

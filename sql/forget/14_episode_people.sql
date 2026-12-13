-- An episode that held the photo is derived from it: drop it, the next consolidation rebuilds it.
-- :eps is the JSON list of those episode ids, read before any row goes.
delete from episode_people where episode_id in (select value from json_each(:eps));

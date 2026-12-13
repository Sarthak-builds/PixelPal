-- Facts that came from the photo, directly or through an episode, go with it.
-- :facts is the JSON list of their ids. Free the supersede pointers first.
update facts set superseded_by = null where superseded_by in (select value from json_each(:facts));

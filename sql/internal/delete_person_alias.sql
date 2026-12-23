-- Drop one alias of a person (undo of add_alias).
delete from person_aliases where person_id = ? and alias = ?;

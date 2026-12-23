-- One row if the person already holds this alias (stored in an add_alias row for its undo).
select 1 from person_aliases where person_id = ? and alias = ?;

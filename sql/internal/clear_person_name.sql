-- Back to "unnamed": the explicit undo of the first rename of an unnamed person.
update persons set display_name = null where id = ?;

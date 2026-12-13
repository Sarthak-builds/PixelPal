-- Facts that hold the document (`holds_*`) go with it. :dnode is 'document:<id>'.
update facts set superseded_by = null where superseded_by in (select id from facts where object = :dnode);

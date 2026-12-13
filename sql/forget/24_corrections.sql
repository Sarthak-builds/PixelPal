delete from corrections where content_hash = :h or instr(payload, :h) > 0;

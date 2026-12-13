delete from review_items where instr(dedupe_key, :h) > 0 or instr(payload, :h) > 0;

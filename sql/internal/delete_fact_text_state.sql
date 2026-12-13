-- The text of a fact that is no longer current is forgotten with its vector (ticket 7.13).
delete from fact_text_state where fact_id = :id;

-- The text hash of a fact whose template text was just embedded (ticket 7.13).
insert into fact_text_state (fact_id, text_hash) values (:id, :hash);

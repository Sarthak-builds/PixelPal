-- One L2-normalised float32 vector per fact, in the same 768-d space as text (ticket 7.13).
insert into vec_txt_fact (fact_id, embedding) values (:id, :embedding);

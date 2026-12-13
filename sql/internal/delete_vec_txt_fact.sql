-- vec0 has no upsert: delete, then insert (same transaction), like the OCR text vectors.
delete from vec_txt_fact where fact_id = :id;

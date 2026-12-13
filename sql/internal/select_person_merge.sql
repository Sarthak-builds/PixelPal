-- One row if the person exists; the column is its tombstone target (null: live).
select merged_into from persons where id = ?;

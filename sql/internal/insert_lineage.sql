-- Link one output row to one input row. A repeated link is ignored.
insert or ignore into lineage (output_kind, output_id, input_kind, input_id, derivation_id)
values (?, ?, ?, ?, ?);

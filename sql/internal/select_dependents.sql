-- Outputs that list this (kind, id) as an input: one step up the lineage.
select distinct output_kind, output_id from lineage
where input_kind = ? and input_id = ?
order by id;

-- Inputs of one output row, with the derivation that linked them. Oldest link first.
select l.input_kind, l.input_id, d.process, d.version
from lineage l
join derivations d on d.id = l.derivation_id
where l.output_kind = ? and l.output_id = ?
order by l.id;

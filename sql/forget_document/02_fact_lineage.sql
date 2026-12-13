delete from lineage where output_kind = 'fact'
  and output_id in (select cast(id as text) from facts where object = :dnode);

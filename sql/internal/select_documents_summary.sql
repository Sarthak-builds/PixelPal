-- One row per document entity with its photo count. Masked number only.
select d.id, d.doc_type, d.masked_number, count(dp.content_hash)
from documents d
left join document_photos dp on dp.document_id = d.id
group by d.id
order by d.id;

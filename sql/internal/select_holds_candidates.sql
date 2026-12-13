-- One row per (document, photo that shows it). Masked data is not needed: ids, type, confidence,
-- photo time and photo hash only. No document number is read here.
select d.id, d.doc_type, dd.confidence, p.taken_at_utc, p.content_hash
from documents d
join document_photos dp on dp.document_id = d.id
join doc_detections dd on dd.content_hash = dp.content_hash
join photos p on p.content_hash = dp.content_hash
order by d.id, p.content_hash;

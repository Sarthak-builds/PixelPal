-- The photos of a document with their masked OCR text (no row of text: null).
select dp.content_hash, pt.text_masked
from document_photos dp
left join photo_text pt on pt.content_hash = dp.content_hash
where dp.document_id = ?
order by dp.content_hash;

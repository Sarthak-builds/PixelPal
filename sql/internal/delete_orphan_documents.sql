-- A document with no photo left is derived data with no evidence: drop it.
delete from documents where id not in (select document_id from document_photos);

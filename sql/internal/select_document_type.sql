-- The type of a document entity; fact text describes documents by type only (ticket 7.13).
select doc_type from documents where id = :id;

-- version: 1
-- find_document (ADR 0014). One row per document entity. MASKED NUMBER ONLY: number_hmac is never
-- selected. :doc_type is a doc_type name or null (null = every type). `photos` are the content
-- hashes of the document photos and `fact_ids` the current holds_* facts; the runner turns both
-- into provenance and drops them from the display row.
select
    d.id as document_id,
    d.doc_type,
    d.masked_number,
    (select count(*) from document_photos dp where dp.document_id = d.id) as photo_count,
    (select group_concat(dp.content_hash, ',') from document_photos dp
      where dp.document_id = d.id) as photos,
    (select group_concat(f.id, ',') from facts f
      where f.object = 'document:' || d.id
        and substr(f.predicate, 1, 6) = 'holds_'
        and f.expired_at is null) as fact_ids
from documents d
where (:doc_type is null or d.doc_type = :doc_type)
order by d.id;

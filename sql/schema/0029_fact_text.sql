-- Short template text per fact, embedded for fact search (spec 07, ticket 7.13; ADR 0012, 0013,
-- 0020). Same 768-d text space as vec_txt_eg2_768: float32, L2-normalised. The text holds
-- names and masked values only, never a document number. Rebuilt by the pass at the end of
-- `pp index`; only facts whose template text changed are embedded.
create virtual table vec_txt_fact using vec0(
    fact_id text primary key,
    embedding float[768] distance_metric=cosine
);

-- The text hash of each embedded fact, so an unchanged fact is not embedded again.
create table fact_text_state (
    fact_id integer primary key,
    text_hash text not null
);

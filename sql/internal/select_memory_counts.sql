-- Counts for the Data page and the Search page. Current rows only: no merged persons, no expired facts.
select
    (select count(*) from photos) as photos,
    (select count(*) from persons where visible = 1 and merged_into is null) as people,
    (select count(*) from places) as places,
    (select count(*) from episodes) as episodes,
    (select count(*) from documents) as documents,
    (select count(*) from facts where expired_at is null) as facts;

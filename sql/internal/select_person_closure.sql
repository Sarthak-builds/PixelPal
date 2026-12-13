-- The person and every person merged into it, however deep.
with recursive tree (id) as (
    select id from persons where id = :p
    union
    select persons.id from persons join tree on persons.merged_into = tree.id
)
select id from tree;

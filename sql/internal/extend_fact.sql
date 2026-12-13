-- The only in-place change to a fact: the support total grows, and world time ends later.
-- :support is the new total, because every fact step recomputes it from all its evidence; a
-- sum would count the old evidence twice.
-- An open end stays open; a later end never shortens an earlier one.
update facts
set support_count = max(support_count, :support),
    valid_to = case
        when valid_to is null then null
        when :valid_to is null then valid_to
        else max(valid_to, :valid_to)
    end
where id = :id;

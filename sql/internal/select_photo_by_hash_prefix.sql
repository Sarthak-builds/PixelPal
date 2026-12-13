-- Photos whose content_hash starts with the given hex prefix (at most 2 rows are enough).
select content_hash from photos where content_hash like ? || '%' order by content_hash limit 2;

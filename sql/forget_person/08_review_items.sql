delete from review_items
where json_extract(payload, '$.person_a') in (select value from json_each(:persons))
   or json_extract(payload, '$.person_b') in (select value from json_each(:persons))
   or json_extract(payload, '$.person_id') in (select value from json_each(:persons))
   or dedupe_key in (select value from json_each(:keys));

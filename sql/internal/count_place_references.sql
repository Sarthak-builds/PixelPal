-- Rows that keep a place alive: corrections that name it and photo places the owner set to it.
select (select count(*) from corrections
        where json_extract(payload, '$.place_id') = ?1)
     + (select count(*) from photo_places where place_id = ?1 and source = 'user');

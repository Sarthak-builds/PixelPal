-- The display name of a person, or null when the person has none (fact text, ticket 7.13).
select display_name from persons where id = :id;

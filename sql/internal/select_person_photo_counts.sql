-- How many different photos each person appears in (for the People wall).
select person_id, count(distinct content_hash) from face_assignments group by person_id;

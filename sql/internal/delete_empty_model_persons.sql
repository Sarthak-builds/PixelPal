-- Derived persons with no face and no owner fact are rebuilt by the next assignment.
delete from persons
where origin = 'model' and merged_into is null and display_name is null and is_self = 0
  and id not in (select person_id from face_assignments)
  and id not in (select merged_into from persons where merged_into is not null)
  and id not in (select person_id from person_aliases);

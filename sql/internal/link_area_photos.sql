update photo_places set place_id = ?1
where source = 'derived' and poi_key is null and lower(locality) = lower(?2);

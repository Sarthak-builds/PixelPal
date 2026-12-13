-- GPS of a photo as text "lat,lon", or '' when it has none. A photo with no GPS still has a row:
-- the `places` job then finishes with no place, it does not wait.
select case when gps_lat is null or gps_lon is null then ''
            else printf('%.7f,%.7f', gps_lat, gps_lon) end
from photos where content_hash = ?;

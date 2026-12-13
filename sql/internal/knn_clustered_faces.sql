-- The k nearest clustered faces to a vector, with cosine distance (1 - similarity).
select face_key, distance
from vec_face_sface
where embedding match ? and k = ? and clustered = 1
order by distance;

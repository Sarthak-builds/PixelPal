-- find_photos retriever (img vectors), large candidate set: vec0 KNN with the year range
-- pushed inside the index. A finer date filter is applied to the result by the caller.
select content_hash
from vec_img_eg2_768
where embedding match :query
  and k = :depth
  and taken_year >= :year_min
  and taken_year <= :year_max
order by distance;

-- Fact search: the k nearest facts to the query vector, best first (ticket 7.13).
select fact_id, distance
from vec_txt_fact
where embedding match :query
  and k = :k
order by distance;

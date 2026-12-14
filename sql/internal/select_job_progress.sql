select stage, status, count(*)
from jobs
group by stage, status;

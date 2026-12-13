select stage, status, count(*), max(attempts)
from jobs
group by stage, status;

-- Home answers in id order: the only source of the confirmed home (ADR 0013).
select op, payload from corrections where op in ('confirm_home', 'reject_home') order by id;

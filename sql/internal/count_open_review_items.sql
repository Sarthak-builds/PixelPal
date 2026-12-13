-- Number of open review items (the web review page shows it).
select count(*) from review_items where status = 'open';

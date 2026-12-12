create virtual table doctor_fts using fts5(body);
insert into doctor_fts(body) values ('hello world');

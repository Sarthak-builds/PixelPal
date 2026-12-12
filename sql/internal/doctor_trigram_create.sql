create virtual table doctor_tri using fts5(body, tokenize = 'trigram');
insert into doctor_tri(body) values ('hello world');

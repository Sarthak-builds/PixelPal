create trigger corrections_no_delete before delete on corrections begin
    select raise(abort, 'corrections are append-only');
end;

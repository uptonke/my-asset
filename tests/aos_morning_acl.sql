create schema auth;
create function auth.uid() returns uuid language sql stable as $$
  select current_setting('test.uid')::uuid
$$;
grant usage on schema auth to authenticated;
create table public.price_reader_owner_v105(id int primary key, owner_uid uuid);
insert into public.price_reader_owner_v105 values (1,'00000000-0000-4000-8000-000000000001');
grant select on public.price_reader_owner_v105 to authenticated;
\ir ../sql/aos_morning_brief_v1.sql
insert into public.aos_morning_brief_v1
select (t at time zone 'Asia/Taipei')::date,t,0,null,false,'synthetic'
from (values (now()),(now()-interval '1 day')) as times(t);
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  if (select count(brief_date) from public.aos_morning_brief_v1) <> 1
    or has_column_privilege('public.aos_morning_brief_v1','body','SELECT')
    or has_table_privilege('public.aos_morning_brief_v1','INSERT,UPDATE,DELETE')
    or has_any_column_privilege('anon','public.aos_morning_brief_v1','SELECT')
    then raise exception 'MORNING_PRIVILEGES'; end if;
end $$;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  if exists(select brief_date from public.aos_morning_brief_v1) then raise exception 'MORNING_OWNER'; end if;
end $$;

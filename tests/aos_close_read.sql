\set ON_ERROR_STOP on
create schema auth;
create function auth.uid() returns uuid language sql stable as $$
  select current_setting('test.uid')::uuid
$$;
grant usage on schema auth to authenticated;
create table public.price_reader_owner_v105(id int primary key, owner_uid uuid);
insert into public.price_reader_owner_v105 values (1,'00000000-0000-4000-8000-000000000001');
\ir ../sql/aos_tw_close_read_v1.sql
do $$
begin
  if has_function_privilege('anon','public.aos_tw_close_v1(date)','EXECUTE')
    or has_function_privilege('aos_close_writer','public.aos_tw_close_v1(date)','EXECUTE')
    or has_function_privilege('service_role','public.aos_tw_close_v1(date)','EXECUTE')
    or has_table_privilege('authenticated','aos_close.reports','SELECT') then
    raise exception 'unexpected access';
  end if;
end $$;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_tw_close_v1(current_date);
  raise exception 'non-owner read';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  payload jsonb := public.aos_tw_close_v1(d);
begin
  if payload->>'archive' is distinct from '78' or payload->>'day' is distinct from d::text
    or payload->>'digest' is distinct from encode(sha256('x'::bytea),'hex')
    or public.aos_tw_close_v1(d+1) is not null then raise exception 'owner read'; end if;
end $$;
reset role;

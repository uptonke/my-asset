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
\ir ../sql/aos_debate_close_v1.sql
begin;
do $$
declare
  sample text := E'加權指數收盤 12345.67 點\n其他內容\n上櫃三大法人買賣超 -1,234 元';
  doc text := jsonb_build_object('report_sha256',encode(sha256(convert_to(sample,'UTF8')),'hex'))::text;
begin
  if has_function_privilege('anon','public.aos_debate_close_v1()','EXECUTE')
     or has_function_privilege('service_role','public.aos_debate_close_v1()','EXECUTE') then
    raise exception 'unexpected debate access';
  end if;
  update aos_close.reports set brief=sample,manifest=doc,manifest_sha256=encode(sha256(convert_to(doc,'UTF8')),'hex');
end $$;
set local role authenticated;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_debate_close_v1();
  raise exception 'non-owner debate read';
exception when insufficient_privilege then null;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  if public.aos_debate_close_v1() is distinct from jsonb_build_object(
    'day',(now() at time zone 'Asia/Taipei')::date,'twse','加權指數收盤 12345.67 點','tpex','上櫃三大法人買賣超 -1,234 元')
    then raise exception 'unexpected debate projection'; end if;
end $$;
reset role;
update aos_close.reports set brief=brief || 'x';
do $$
begin
  if public.aos_debate_close_v1() is not null then raise exception 'replaced brief'; end if;
end $$;
rollback;

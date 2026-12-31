\set ON_ERROR_STOP on
create schema auth;
create function auth.uid() returns uuid language sql stable as $$
  select current_setting('test.uid')::uuid
$$;
grant usage on schema auth to authenticated;
create table public.price_reader_owner_v105(id int primary key, owner_uid uuid);
insert into public.price_reader_owner_v105 values (1,'00000000-0000-4000-8000-000000000001');
grant select on public.price_reader_owner_v105 to authenticated;
\ir ../sql/aos_morning_brief_v1.sql

set test.uid='00000000-0000-4000-8000-000000000001';
set role authenticated;
do $$
begin
  if public.morning_status_v1() is not null then raise exception 'expected missing'; end if;
  if has_any_column_privilege('anon','public.aos_morning_brief_v1','SELECT')
    or has_any_column_privilege('authenticated','public.aos_morning_brief_v1','INSERT,UPDATE,SELECT')
    or has_function_privilege('anon','public.morning_status_v1()','EXECUTE')
    or has_schema_privilege('authenticated','morning_private','USAGE')
    then raise exception 'browser privileges'; end if;
end $$;
reset role;
insert into public.aos_morning_brief_v1
select (t at time zone 'Asia/Taipei')::date,t,1,'old',false from (select now()-interval '1 day' t) d;
set role authenticated;
do $$
begin
  if public.morning_status_v1() is distinct from jsonb_build_object('expired',
      (now() at time zone 'Asia/Taipei')::date - 1) then raise exception 'expected date only'; end if;
end $$;
reset role;
set role muse_gateway;
do $$
declare
  payload jsonb := jsonb_build_object('version','AOS_MACRO_BRIEF_V1',
    'date',(now() at time zone 'Asia/Taipei')::date,'at',floor(extract(epoch from now())*1000)::bigint,
    'count',1,'headline','synthetic','limited',false);
begin
  if has_any_column_privilege('public.price_reader_owner_v105','SELECT,UPDATE')
    or has_any_column_privilege('public.aos_morning_brief_v1','SELECT,INSERT,UPDATE')
    or has_table_privilege('morning_private.attempts','SELECT,INSERT,UPDATE,DELETE')
    or has_function_privilege('public.morning_status_v1()','EXECUTE') then raise exception 'writer privileges'; end if;
  if morning_private.deliver('check',null,gen_random_uuid()) <> 'MISSING' then raise exception 'check'; end if;
  if morning_private.deliver('repair',payload,gen_random_uuid()) <> 'STORED' then raise exception 'repair missing'; end if;
  if morning_private.deliver('publish',payload,gen_random_uuid()) <> 'STORED' then raise exception 'write'; end if;
  if morning_private.deliver('publish',payload || '{"headline":"replacement"}',gen_random_uuid()) <> 'STORED'
    then raise exception 'overwrite'; end if;
  if morning_private.deliver('repair',payload,gen_random_uuid()) <> 'PRESENT' then raise exception 'repair overwrote'; end if;
  if morning_private.deliver('publish',payload || '{"body":"forbidden"}',gen_random_uuid()) <> 'INVALID'
    or morning_private.deliver('publish',payload || '{"date":"2000-01-01"}',gen_random_uuid()) <> 'INVALID'
    then raise exception 'scope'; end if;
end $$;
reset role;
do $$
begin
  if (select count(*) from public.aos_morning_brief_v1) <> 2
    or (select count(*) from morning_private.attempts where outcome='INVALID') <> 2
    then raise exception 'audit or duplicate'; end if;
end $$;
set role authenticated;
do $$
begin
  if public.morning_status_v1()->>'headline' is distinct from 'replacement' then raise exception 'readback'; end if;
end $$;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.morning_status_v1();
  raise exception 'non-owner read';
exception when insufficient_privilege then null;
end $$;
reset role;
\ir ../sql/aos_morning_brief_v2.sql
set role authenticated;
do $$
begin
  perform public.aos_debate_morning_v2();
  raise exception 'non-owner news read';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  if public.aos_debate_morning_v2() is not null then raise exception 'legacy fallback'; end if;
end $$;
reset role;
set role muse_gateway;
do $$
declare
  stamp bigint := floor(extract(epoch from now())*1000)::bigint;
  story jsonb := jsonb_build_object('title','first','summary','sample','source','wire','published_at',stamp-1000);
  payload jsonb := jsonb_build_object('version','AOS_MACRO_BRIEF_V2','date',(now() at time zone 'Asia/Taipei')::date,
    'at',stamp,'count',2,'headline','first','limited',false,'items',jsonb_build_array(story,story || '{"title":"second"}'));
begin
  if has_function_privilege('public.aos_debate_morning_v2()','EXECUTE') then raise exception 'writer read'; end if;
  if morning_private.deliver('publish',payload,gen_random_uuid()) <> 'STORED'
    or morning_private.deliver('publish',payload || '{"count":1}',gen_random_uuid()) <> 'INVALID'
    or morning_private.deliver('publish',jsonb_set(payload,'{items,1,private}','true'),gen_random_uuid()) <> 'INVALID'
    or morning_private.deliver('publish',jsonb_set(payload,'{items,1,published_at}',to_jsonb(stamp+1)),gen_random_uuid()) <> 'INVALID'
    or morning_private.deliver('publish',jsonb_set(payload,'{items,1}',story),gen_random_uuid()) <> 'INVALID'
    or morning_private.deliver('repair',payload,gen_random_uuid()) <> 'PRESENT'
    then raise exception 'full news contract'; end if;
end $$;
reset role;
set role authenticated;
do $$
begin
  if public.aos_debate_morning_v2() #>> '{items,1,title}' is distinct from 'second'
    or public.morning_status_v1() ? 'items' then raise exception 'full news projection'; end if;
end $$;
reset role;
\ir ../sql/aos_latest_morning_v1.sql
begin;
update public.aos_morning_brief_v1 set brief_date=brief_date-3,completed_at=completed_at-interval '3 days'
  where news_items is not null;
set local role authenticated;
do $$
begin
  if public.aos_latest_morning_v1()->>'date' is distinct from ((now() at time zone 'Asia/Taipei')::date-1)::text
    then raise exception 'latest morning must not skip a newer incomplete delivery'; end if;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_latest_morning_v1();
  raise exception 'non-owner latest read';
exception when insufficient_privilege then null;
end $$;
rollback;

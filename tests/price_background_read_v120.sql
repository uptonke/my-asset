\set ON_ERROR_STOP on
-- Disposable database only. No production data or credentials.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
create schema auth;
create table auth.users(id uuid primary key,email_confirmed_at timestamptz,deleted_at timestamptz);
create function auth.uid() returns uuid language sql stable as
$$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
grant usage on schema auth to authenticated,anon;
grant execute on function auth.uid() to authenticated,anon;
insert into auth.users values('00000000-0000-4000-8000-000000000001',now(),null);
create table public.agent_research_telemetry_v1861(owner_id uuid);
insert into public.agent_research_telemetry_v1861 values('00000000-0000-4000-8000-000000000001');
create table public.portfolio_db(id bigint primary key,settings jsonb);
insert into public.portfolio_db values(1,'{"sheetUrl":"https://example.test/synthetic"}');
grant select on public.portfolio_db to authenticated;
\ir ../sql/price_snapshot_v100.sql
\ir ../sql/price_owner_read_v105.sql
insert into public.price_snapshot_v100(id,source_sha256,fetched_at,prices,quote_count)
select 1,encode(sha256(convert_to(settings->>'sheetUrl','UTF8')),'hex'),now()-interval '120 minutes','{"TEST":10}',1 from public.portfolio_db;
select set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000001',false);
set role authenticated;
do $$ begin
 if public.price_read_v105() is not null then raise exception 'OLD_POLICY_UNEXPECTEDLY_ACCEPTS_120_MIN'; end if;
end $$;
reset role;
\echo PRICE_V120_OLD_POLICY_DENIES_120_MIN
\ir ../sql/price_background_read_v120.sql
-- Same outer statement_timestamp for update and reads inside this block.
do $$
declare fixture record; got boolean;
begin
 for fixture in select * from (values
  ('fresh', interval '0 seconds',true,true),
  ('120m', interval '120 minutes',true,true),
  ('135m exact', interval '135 minutes',true,true),
  ('135m exceeded', interval '135 minutes 0.000001 seconds',true,false),
  ('future', interval '-0.000001 seconds',true,false),
  ('wrong source', interval '1 minute',false,false)
 ) as f(label,age,source_ok,expected)
 loop
  update public.price_snapshot_v100 set fetched_at=statement_timestamp()-fixture.age,
    source_sha256=case when fixture.source_ok then
      (select encode(sha256(convert_to(settings->>'sheetUrl','UTF8')),'hex') from public.portfolio_db where id=1)
      else repeat('b',64) end;
  perform set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000001',true);
  execute 'set local role authenticated';
  got:=public.price_read_v105() is not null;
  if got is distinct from fixture.expected then raise exception 'OWNER_CASE_FAILED: %',fixture.label; end if;
  if (select count(*) from public.price_snapshot_v100) <> (case when fixture.expected then 1 else 0 end) then
    raise exception 'DIRECT_READ_CASE_FAILED: %',fixture.label;
  end if;
  execute 'reset role';
 end loop;
 update public.price_snapshot_v100 set fetched_at=statement_timestamp()-interval '120 minutes',
  source_sha256=(select encode(sha256(convert_to(settings->>'sheetUrl','UTF8')),'hex') from public.portfolio_db where id=1);
 perform set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000002',true);
 execute 'set local role authenticated';
 if public.price_read_v105() is not null or (select count(*) from public.price_snapshot_v100)<>0 then raise exception 'NON_OWNER_READ'; end if;
 perform set_config('request.jwt.claim.sub','',true);
 if public.price_read_v105() is not null then raise exception 'MISSING_UID_READ'; end if;
 execute 'reset role';
 if has_table_privilege('anon','public.price_snapshot_v100','SELECT') or
    has_function_privilege('anon','public.price_read_v105()','EXECUTE') or
    has_table_privilege('authenticated','public.price_snapshot_v100','INSERT,UPDATE,DELETE,TRUNCATE') or
    not has_table_privilege('authenticated','public.price_snapshot_v100','SELECT') or
    not has_function_privilege('authenticated','public.price_read_v105()','EXECUTE') then raise exception 'GRANT_DRIFT'; end if;
 if not (select relrowsecurity from pg_class where oid='public.price_snapshot_v100'::regclass) then raise exception 'RLS_DISABLED'; end if;
 execute 'set local role anon';
 begin
  perform public.price_read_v105();
  raise exception 'ANON_RPC_ALLOWED';
 exception when insufficient_privilege then null; end;
 execute 'reset role';
end $$;
\echo PRICE_V120_DISPOSABLE_SQL_PASS

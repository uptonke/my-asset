\set ON_ERROR_STOP on
-- Disposable PostgreSQL only. No production credentials or data.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin;
create schema auth;
create table auth.users(id uuid primary key);
create function auth.uid() returns uuid language sql stable
as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
insert into auth.users values ('11111111-1111-4111-8111-111111111111'),('22222222-2222-4222-8222-222222222222');
create table public.portfolio_db(
  id bigint primary key, ledger_data jsonb, history_data jsonb
);
insert into public.portfolio_db values (1,'[]','[]');
grant select,insert,update,delete on public.portfolio_db to authenticated,anon,service_role;
\ir ../sql/performance_attribution.sql
\ir ../sql/attribution_policy_v27.sql
\ir ../sql/attribution_publish_timeout_v131.sql
\ir ../sql/attribution_publish_timeout_v131.sql
do $test$
begin
  if not exists(select 1 from pg_proc where oid='public.publish_performance_attribution_v27(bigint,jsonb,jsonb,jsonb,jsonb)'::regprocedure and 'statement_timeout=60s'=any(proconfig) and not prosecdef) then
    raise exception 'Scoped timeout or invoker contract missing';
  end if;
  if has_function_privilege('anon','public.publish_performance_attribution_v27(bigint,jsonb,jsonb,jsonb,jsonb)','execute') or has_function_privilege('authenticated','public.publish_performance_attribution_v27(bigint,jsonb,jsonb,jsonb,jsonb)','execute') or not has_function_privilege('service_role','public.publish_performance_attribution_v27(bigint,jsonb,jsonb,jsonb,jsonb)','execute') then
    raise exception 'Publisher permissions changed';
  end if;
end;
$test$;
set role service_role;
do $test$
begin
  if public.publish_performance_attribution_v27(1,'[]','[]',null,'{"test":true}') is distinct from true then raise exception 'Valid publication refused'; end if;
  if public.publish_performance_attribution_v27(1,'[1]','[]',null,'{}') is distinct from false then raise exception 'Stale CAS accepted'; end if;
  if (select performance_attribution from public.portfolio_db where id=1) is distinct from '{"test":true}'::jsonb then raise exception 'Publication changed unexpectedly'; end if;
end;
$test$;
reset role;
\ir ../sql/portfolio_policy_monitoring_v44.sql
\ir ../sql/policy_console_v47.sql
-- Migration is idempotent and never authorizes a user or approves anything.
\ir ../sql/policy_console_v47.sql
do $test$
begin
  if exists(select 1 from policy_admin_private.approvers) then raise exception 'Unexpected authorization'; end if;
  if (select attribution_benchmark_policy from public.portfolio_db where id=1) is not null then raise exception 'Unexpected policy'; end if;
  if has_function_privilege('anon','public.approve_policy_v47(text,jsonb,jsonb,jsonb,jsonb,date,boolean)','execute') then raise exception 'Anon can approve'; end if;
  if has_function_privilege('authenticated','public.append_allocation_policy_v44(bigint,jsonb,jsonb,jsonb,jsonb,date,boolean)','execute') then raise exception 'Underlying RPC exposed'; end if;
end;
$test$;
insert into policy_admin_private.approvers(user_id) values ('11111111-1111-4111-8111-111111111111');
update public.portfolio_db set performance_attribution='{"engine_version":"test"}' where id=1;
set role authenticated;
set request.jwt.claim.sub='22222222-2222-4222-8222-222222222222';
do $test$
begin
  begin
    perform public.get_policy_console_v47();
    raise exception 'Unauthorized read succeeded';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.approve_policy_v47('benchmark',null,'{}','{}','{}',current_date+2,true);
    raise exception 'Unauthorized approval succeeded';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.portfolio_db set attribution_benchmark_policy='{}' where id=1;
    raise exception 'Direct policy update succeeded';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.portfolio_db where id=1;
    raise exception 'Direct policy deletion succeeded';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.portfolio_db(id,attribution_benchmark_policy) values (2,'{}');
    raise exception 'Direct insert succeeded';
  exception when insufficient_privilege then null;
  end;
end;
$test$;
set request.jwt.claim.sub='11111111-1111-4111-8111-111111111111';
do $test$
declare
  p jsonb;
  first_policy jsonb;
  w jsonb := '{"global_equity":0.6,"taiwan_equity":0.2,"cash":0.1,"gold":0.05,"crypto":0.05}';
  b jsonb := '{"global_equity":{"min":0.5,"max":0.7},"taiwan_equity":{"min":0.1,"max":0.3},"cash":{"min":0.05,"max":0.2},"gold":{"min":0,"max":0.1},"crypto":{"min":0,"max":0.1}}';
  d date := (clock_timestamp() at time zone 'Asia/Taipei')::date+2;
begin
  if public.get_policy_console_v47()->'policy' is distinct from 'null'::jsonb then raise exception 'Initial policy not empty'; end if;
  begin
    perform public.approve_policy_v47('benchmark',null,w,'{}','{}',d,false);
    raise exception 'Missing confirmation accepted' using errcode='XX000';
  exception when raise_exception then null;
  end;
  if public.approve_policy_v47('benchmark',null,w,'{}','{}',d,true) is distinct from true then raise exception 'Approval failed'; end if;
  p:=public.get_policy_console_v47()->'policy';
  first_policy:=p->'versions'->0;
  if public.approve_policy_v47('allocation',null,w,b,'{}',d,true) is distinct from false then raise exception 'Stale CAS accepted'; end if;
  if public.approve_policy_v47('allocation',p,w,b,'{"max_usd_weight_pct":80}',d,true) is distinct from true then raise exception 'Allocation approval failed'; end if;
  p:=public.get_policy_console_v47()->'policy';
  if p->'versions'->0 is distinct from first_policy or jsonb_array_length(p->'allocation_versions')<>1 then raise exception 'History lost'; end if;
  if public.approve_policy_v47('benchmark',p,w,'{}','{}',d+1,true) is distinct from true then raise exception 'Append failed'; end if;
  p:=public.get_policy_console_v47()->'policy';
  if jsonb_array_length(p->'versions')<>2 or p->'versions'->0 is distinct from first_policy or jsonb_array_length(p->'allocation_versions')<>1 then raise exception 'History lost after append'; end if;
  if (select performance_attribution from public.portfolio_db where id=1) is not null then raise exception 'Report not invalidated'; end if;
  begin
    update public.portfolio_db set attribution_benchmark_policy=null where id=1;
    raise exception 'Direct overwrite accepted';
  exception when insufficient_privilege then null;
  end;
  -- Existing app-style upsert (no policy field) still works and preserves history.
  insert into public.portfolio_db(id,ledger_data,history_data) values(1,'[1]','[]')
  on conflict(id) do update set ledger_data=excluded.ledger_data,history_data=excluded.history_data;
  if (select attribution_benchmark_policy from public.portfolio_db where id=1) is distinct from p then raise exception 'Upsert damaged policy'; end if;
end;
$test$;
reset role;
-- JSONB normalizes scientific notation without changing decimal values.
do $test$
declare
  sent jsonb := '{"v":1.2345678901234567e20,"tiny":1e-7,"flag":true}'::jsonb;
begin
  if sent is distinct from '{"v":123456789012345670000,"tiny":0.0000001,"flag":true}'::jsonb then
    raise exception 'Exact decimal JSONB representation changed';
  end if;
  if sent is not distinct from '{"v":123456789012345670001,"tiny":0.0000001,"flag":true}'::jsonb then
    raise exception 'Different decimal unexpectedly equal';
  end if;
  if (sent::text)::jsonb is distinct from sent then
    raise exception 'Textual JSONB roundtrip changed value';
  end if;
end;
$test$;
\ir ../sql/attribution_report_storage_v132.sql
\ir ../sql/attribution_report_storage_v132.sql
-- Use the existing synthetic row and permissions; explicit RLS for the
-- visibility test models a caller who cannot select the parent row.
do $test$
begin
  if has_function_privilege('anon','public.get_econometrics_detail_v132(bigint,uuid)','execute')
    or has_function_privilege('authenticated','public.verify_econometrics_detail_v132(bigint,uuid)','execute')
    or has_function_privilege('authenticated','public.publish_performance_attribution_split_v132(bigint,jsonb,jsonb,jsonb,jsonb,uuid,jsonb)','execute')
    or has_table_privilege('authenticated','attribution_detail_private.econometrics_latest','update') then
    raise exception 'Split report permissions unsafe';
  end if;
end;
$test$;
set role service_role;
do $test$
declare
  p public.portfolio_db%rowtype;
  rid uuid := '11111111-1111-4111-8111-111111111111';
  summary jsonb := '{"financial_econometrics":{"storage":"SPLIT_V1","report_id":"11111111-1111-4111-8111-111111111111","version":"1.3","status":"RESEARCH_ONLY"}}';
  detail jsonb := '{"version":"1.3","status":"RESEARCH_ONLY","research_only":true,"execution_permission":false,"panel":{"rows":[[1,2]],"assets":[]}}';
begin
  select * into strict p from public.portfolio_db where id=1;
  if public.publish_performance_attribution_split_v132(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,summary,rid,detail) is distinct from true then
    raise exception 'Split publication failed';
  end if;
  if public.verify_econometrics_detail_v132(1,rid)::jsonb is distinct from detail then raise exception 'Detail loss'; end if;
  if public.publish_performance_attribution_split_v132(1,'["stale"]',p.history_data,p.attribution_benchmark_policy,summary,rid,detail) is distinct from false then
    raise exception 'Stale split CAS accepted';
  end if;
end;
$test$;
reset role;
set role authenticated;
do $test$
declare d jsonb;
begin
  d:=public.get_econometrics_detail_v132(1,'11111111-1111-4111-8111-111111111111');
  if d is null or d->'panel' ? 'rows' or d->'panel'->'assets' is distinct from '[]'::jsonb then raise exception 'Invalid lazy view'; end if;
  if public.get_econometrics_detail_v132(1,'22222222-2222-4222-8222-222222222222') is not null then raise exception 'Wrong version visible'; end if;
end;
$test$;
reset role;
alter table public.portfolio_db enable row level security;
create policy split_test_service on public.portfolio_db for all to service_role using (true) with check (true);
set role authenticated;
do $test$
begin
  if public.get_econometrics_detail_v132(1,'11111111-1111-4111-8111-111111111111') is not null then raise exception 'Parent RLS bypass'; end if;
end;
$test$;
reset role;
alter table public.portfolio_db disable row level security;
set role service_role;
update public.portfolio_db set ledger_data='["changed"]' where id=1;
reset role;
set role authenticated;
do $test$
begin
  if public.get_econometrics_detail_v132(1,'11111111-1111-4111-8111-111111111111') is not null then raise exception 'Invalidated detail visible'; end if;
end;
$test$;
reset role;
\ir ../sql/attribution_report_chunked_v133.sql
\ir ../sql/attribution_report_chunked_v133.sql
do $test$
begin
  if has_function_privilege('anon','public.get_econometrics_detail_v132(bigint,uuid)','execute')
    or has_function_privilege('authenticated','public.stage_econometrics_chunk_v133(bigint,uuid,integer,text,text)','execute')
    or has_function_privilege('authenticated','public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb)','execute')
    or has_function_privilege('authenticated','public.verify_econometrics_chunk_v133(bigint,uuid,integer)','execute')
    or has_table_privilege('authenticated','attribution_detail_private.econometrics_chunks','insert') then
    raise exception 'Chunk permissions unsafe';
  end if;
end;
$test$;
set role service_role;
do $test$
declare
  p public.portfolio_db%rowtype;
  rid uuid:='33333333-3333-4333-8333-333333333333';
  oldid uuid:='11111111-1111-4111-8111-111111111111';
  a text:='{"version":"1.3","status":"RESEARCH_ONLY","research_only":true,';
  b text:='"execution_permission":false,"panel":{"rows":[[1,2]],"assets":[]},"text":"中文"}';
  summary jsonb;
  oldsummary jsonb:=jsonb_build_object('generated_at','old','financial_econometrics',
    jsonb_build_object('storage','SPLIT_V1','report_id',oldid,'version','1.3','status','RESEARCH_ONLY'));
begin
  select * into strict p from public.portfolio_db where id=1;
  if public.publish_performance_attribution_split_v132(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,oldsummary,oldid,
      (a||b)::jsonb) is distinct from true then raise exception 'Legacy publication failed'; end if;
  if public.get_econometrics_detail_v132(1,oldid) is null then raise exception 'Legacy reader broken'; end if;
  summary:=jsonb_build_object('generated_at','new','financial_econometrics',
    jsonb_build_object('storage','SPLIT_V1','detail_format','CHUNKED_JSON_V1','report_id',rid,
      'version','1.3','status','RESEARCH_ONLY','research_only',true,'execution_permission',false,
      'part_count',2,'detail_bytes',octet_length(a||b),'detail_sha256',encode(sha256(convert_to(a||b,'UTF8')),'hex')));
  if public.stage_econometrics_chunk_v133(1,rid,0,a,encode(sha256(convert_to(a,'UTF8')),'hex')) is distinct from true then raise exception 'Stage failed'; end if;
  if public.stage_econometrics_chunk_v133(1,rid,0,a,encode(sha256(convert_to(a,'UTF8')),'hex')) is distinct from true then raise exception 'Retry failed'; end if;
  if public.stage_econometrics_chunk_v133(1,rid,0,b,encode(sha256(convert_to(b,'UTF8')),'hex')) is distinct from false then raise exception 'Immutable chunk overwritten'; end if;
  if public.get_econometrics_detail_v132(1,rid) is not null then raise exception 'Staging visible'; end if;
  begin
    perform public.finalize_econometrics_report_v133(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,'old',summary);
    raise exception 'Incomplete chunk publication accepted';
  exception when invalid_parameter_value then null;
  end;
  if (select performance_attribution from public.portfolio_db where id=1) is distinct from oldsummary then raise exception 'Prior report lost'; end if;
  if public.stage_econometrics_chunk_v133(1,rid,1,b,encode(sha256(convert_to(b,'UTF8')),'hex')) is distinct from true then raise exception 'Second stage failed'; end if;
  if public.finalize_econometrics_report_v133(1,'["stale"]',p.history_data,p.attribution_benchmark_policy,'old',summary) is distinct from false then raise exception 'Source CAS bypass'; end if;
  if public.finalize_econometrics_report_v133(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,'stale',summary) is distinct from false then raise exception 'Publisher CAS bypass'; end if;
  begin
    perform public.finalize_econometrics_report_v133(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,'old',jsonb_set(summary,'{financial_econometrics,detail_sha256}',to_jsonb(repeat('0',64))));
    raise exception 'Bad digest accepted';
  exception when invalid_parameter_value then null;
  end;
  if public.finalize_econometrics_report_v133(1,p.ledger_data,p.history_data,p.attribution_benchmark_policy,'old',summary) is distinct from true then raise exception 'Complete publication refused'; end if;
  if public.verify_econometrics_detail_v132(1,rid) is distinct from a||b then raise exception 'Exact readback mismatch'; end if;
  if public.verify_econometrics_chunk_v133(1,rid,0) is distinct from a then raise exception 'Chunk readback mismatch'; end if;
  if public.get_econometrics_detail_v132(1,oldid) is not null then raise exception 'Old report still visible'; end if;
  if public.stage_econometrics_chunk_v133(1,rid,2,b,encode(sha256(convert_to(b,'UTF8')),'hex')) is distinct from false then raise exception 'Published chunk set mutated'; end if;
end;
$test$;
reset role;
set role authenticated;
do $test$
declare d jsonb;
begin
  d:=public.get_econometrics_detail_v132(1,'33333333-3333-4333-8333-333333333333');
  if d is null or d->'panel' ? 'rows' or d->>'text' is distinct from '中文' then raise exception 'Chunked lazy view failed'; end if;
end;
$test$;
reset role;
alter table public.portfolio_db enable row level security;
set role authenticated;
do $test$
begin
  if public.get_econometrics_detail_v132(1,'33333333-3333-4333-8333-333333333333') is not null then raise exception 'Chunk parent RLS bypass'; end if;
  if exists(select 1 from attribution_detail_private.econometrics_chunks) then raise exception 'Chunk RLS bypass'; end if;
end;
$test$;
reset role;
alter table public.portfolio_db disable row level security;
-- Old inactive batches expire; active batch remains, regardless of age.
insert into attribution_detail_private.econometrics_chunks(row_id,report_id,part_no,body,created_at)
values(1,'44444444-4444-4444-8444-444444444444',0,'old',clock_timestamp()-interval '2 days');
update attribution_detail_private.econometrics_chunks set created_at=clock_timestamp()-interval '2 days'
where report_id='33333333-3333-4333-8333-333333333333';
set role service_role;
do $test$
begin
  if public.cleanup_econometrics_chunks_v133(1)<>1 then raise exception 'Unexpected cleanup count'; end if;
  if public.verify_econometrics_detail_v132(1,'33333333-3333-4333-8333-333333333333') is null then raise exception 'Active chunks deleted'; end if;
end;
$test$;
update public.portfolio_db set ledger_data='["changed again"]' where id=1;
reset role;
set role authenticated;
do $test$
begin
  if public.get_econometrics_detail_v132(1,'33333333-3333-4333-8333-333333333333') is not null then raise exception 'Invalidated chunked detail visible'; end if;
end;
$test$;
reset role;
select 'Policy RPC integration passed' as result;

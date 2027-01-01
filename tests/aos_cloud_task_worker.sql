\set ON_ERROR_STOP on
create temp table jobs_before_worker as table cron.jobs;
\ir ../sql/aos_cloud_task_worker_v1.sql
set test.uid='00000000-0000-4000-8000-000000000001';
set test.http='204';
select set_config('request.headers',json_build_object('x-aos-task-key',repeat('b',64))::text,false);
do $$
declare
  r text;
begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if has_table_privilege(r,'aos_tasks.worker_key','select') or
       has_function_privilege(r,'aos_tasks.dispatch_next()','execute') or
       has_function_privilege(r,'public.aos_task_worker_v1(text,uuid,uuid,date,text,text)','execute')<>(r='anon')
       then raise exception 'worker ACL'; end if;
  end loop;
  if exists (table cron.jobs except all table jobs_before_worker)
    or exists (table jobs_before_worker except all table cron.jobs)
    then raise exception 'unexpected schedule'; end if;
  perform aos_tasks.dispatch_next();
  perform public.aos_task_worker_v1('claim',gen_random_uuid());
  raise exception 'enabled by default';
exception when insufficient_privilege then null;
end $$;

insert into aos_tasks.worker_key(key_hash) values(sha256(convert_to(repeat('b',64),'UTF8')));
update aos_tasks.policy set rules='{"max_single_pct":80}' where kind='HOLDINGS';
insert into aos_close.reports(market_day,status,manifest,manifest_sha256,brief,replay_zip)
  select market_day-1,status,manifest,manifest_sha256,brief,replay_zip from aos_close.reports
  where market_day=(now() at time zone 'Asia/Taipei')::date;
set role authenticated;
select public.aos_task_submit_v1('20000000-0000-4000-8000-000000000001','HOLDINGS',now()+interval '30 seconds');
reset role;
do $$
begin
  perform set_config('test.http','403',true);
  begin
    perform aos_tasks.dispatch_next();
    raise exception 'failure ignored';
  exception when raise_exception then
    if sqlerrm<>'DISPATCH_HTTP_403' then raise; end if;
  end;
  perform set_config('test.http','204',true);
  perform aos_tasks.dispatch_next();
  perform aos_tasks.dispatch_next();
  if (select count(*) from cron.calls where url like '%/aos-cloud-task.yml/dispatches')<>1 or
    not exists(select from cron.calls where url like '%/aos-cloud-task.yml/dispatches'
      and body='{"ref":"main","inputs":{"request_id":"20000000-0000-4000-8000-000000000001"}}') then
    raise exception 'dispatch contract'; end if;
end $$;

set role anon;
do $$
declare
  k uuid := '20000000-0000-4000-8000-000000000001';
  receipt jsonb;
  t uuid;
  rows_read jsonb;
  a text;
begin
  begin
    perform set_config('request.headers','{}',true);
    perform public.aos_task_worker_v1('claim',k);
    raise exception 'unauthorized';
  exception when insufficient_privilege then null; end;
  receipt := public.aos_task_worker_v1('claim',k);
  t := (receipt->>'ticket')::uuid;
  if t is null or receipt#>>'{rules,max_single_pct}' is distinct from '80' or
     public.aos_task_worker_v1('claim',k) is distinct from 'null'::jsonb then raise exception 'claim'; end if;
  begin
    perform public.aos_task_worker_v1('ledger',k,gen_random_uuid());
    raise exception 'wrong ticket';
  exception when insufficient_privilege then null; end;
  foreach a in array array['batch','morning','finish'] loop
    begin
      perform public.aos_task_worker_v1(a,k,t,current_date,'DELIVERED','premature');
      raise exception 'scope';
    exception when insufficient_privilege then null; end;
  end loop;
  rows_read := public.aos_task_worker_v1('ledger',k,t);
  if rows_read#>>'{0,ledger_data,0,ticker}' is distinct from '1111' or rows_read::text ~ 'secret|2222' then
    raise exception 'projection'; end if;
  begin
    perform public.aos_task_worker_v1('ledger',k,t);
    raise exception 'replayed';
  exception when insufficient_privilege then null; end;
  if public.aos_task_worker_v1('finish',k,t,outcome=>'DELIVERED',body=>'synthetic') is distinct from 'true'::jsonb
    then raise exception 'delivery'; end if;
end $$;
reset role;
do $$
declare
  k uuid := gen_random_uuid();
  d date := (now() at time zone 'Asia/Taipei')::date;
  t uuid;
begin
  perform public.aos_task_submit_v1(k,'DAILY',now()+interval '30 seconds');
  t := (public.aos_task_worker_v1('claim',k)->>'ticket')::uuid;
  begin
    perform public.aos_task_worker_v1('ledger',k,t);
    raise exception 'ledger before batches';
  exception when insufficient_privilege then null; end;
  perform public.aos_task_worker_v1('batch',k,t,d);
  perform public.aos_task_worker_v1('batch',k,t,d-1);
  perform public.aos_task_worker_v1('morning',k,t);
  perform public.aos_task_worker_v1('ledger',k,t);
  if public.aos_task_worker_v1('finish',k,t,outcome=>'PARTIAL',body=>'partial') is distinct from 'true'::jsonb
    then raise exception 'partial'; end if;
  k := gen_random_uuid();
  perform public.aos_task_submit_v1(k,'TW_CLOSE',now()+interval '30 seconds');
  t := (public.aos_task_worker_v1('claim',k)->>'ticket')::uuid;
  update aos_tasks.worker_key set key_hash=key_hash;
  if public.aos_task_read_v1(k)->>'status' is distinct from 'INTERRUPTED' then raise exception 'rotation'; end if;
  begin
    perform public.aos_task_worker_v1('finish',k,t,outcome=>'BLOCKED');
    raise exception 'revoked';
  exception when insufficient_privilege then null; end;
end $$;

\ir aos_cloud_task_risk.sql
\ir aos_meeting.sql
\ir aos_weekly_compare.sql

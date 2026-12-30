\set ON_ERROR_STOP on
do $$ begin
  if current_database() <> 'close_disposable' then raise exception 'disposable only'; end if;
end $$;
\ir ../sql/aos_hq_research_v1.sql
begin;
set local test.slot='18:35';
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_hq_research_v1();
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
reset role;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
  uid uuid := auth.uid();
  id uuid := gen_random_uuid();
  snapshot jsonb;
  stamp timestamp := aos_daily.local_time();
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_hq_research_v1()','execute') <> (r='authenticated')
      then raise exception 'ACL'; end if;
  end loop;
  update aos_tasks.policy set kind=kind where owner_uid=uid;
  delete from aos_daily.runs where owner_uid=uid;
  insert into aos_daily.runs(owner_uid,day,slot,generation,started,status,report)
    select uid,stamp::date,1,generation,stamp,'PARTIAL','private body' from aos_daily.consent where owner_uid=uid;
  insert into aos_tasks.jobs(request_id,owner_uid,kind,generation,queued_at,started_at,finished_at,status,report,meeting_us)
    select id,uid,kind,generation,now(),now(),now(),'DELIVERED','private body',array[0,1,2,3]
    from aos_tasks.policy where owner_uid=uid and kind='HOLDINGS';
  snapshot := public.aos_hq_research_v1();
  if snapshot#>>'{daily,status}' is distinct from 'PARTIAL' or snapshot#>>'{reviews,0,state}' is distinct from 'AWAITING_REVIEW'
    or snapshot#>>'{meetings,0,task_id}' is distinct from id::text or snapshot::text ~ 'private|report|owner_uid|ticket|generation'
    then raise exception 'unsafe projection'; end if;
  perform public.aos_task_review_v1(id,gen_random_uuid(),encode(sha256(convert_to('private body','UTF8')),'hex'),
    'RETURN','CHECK_SOURCE',now()+interval '45 seconds');
  snapshot := public.aos_hq_research_v1();
  if snapshot->'reviews' is distinct from jsonb_build_array(jsonb_build_object('task_id',id,'state','RETURNED'))
    then raise exception 'review'; end if;
  update aos_tasks.jobs set report='changed' where request_id=id;
  update aos_daily.runs set started=stamp-interval '15 minutes',status='RUNNING',report=null where owner_uid=uid;
  snapshot := public.aos_hq_research_v1();
  if snapshot->'reviews' is distinct from '[]'::jsonb or snapshot#>>'{daily,status}' is distinct from 'INTERRUPTED'
    then raise exception 'stale receipt or interrupted'; end if;
  delete from aos_daily.scopes where agent='CRO';
  delete from aos_tasks.policy where owner_uid=uid;
  snapshot := public.aos_hq_research_v1();
  if snapshot is distinct from '{"version":"AOS_HQ_RESEARCH_V1","daily":null,"tasks":[],"reviews":[],"meetings":[]}'::jsonb
    then raise exception 'revocation'; end if;
end $$;
set local role authenticated;
do $$ begin
  if public.aos_hq_research_v1()->'tasks' is distinct from '[]'::jsonb then raise exception 'owner read'; end if;
end $$;
rollback;
\ir ../sql/aos_role_progress_v1.sql
begin;
set local test.slot='18:35';
set local test.uid='00000000-0000-4000-8000-000000000001';
select set_config('request.headers',json_build_object('x-aos-task-key',repeat('b',64))::text,true);
do $$
declare
  k uuid := gen_random_uuid();
  t uuid;
  receipt jsonb;
  phase text;
  r text;
begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if has_function_privilege(r,'aos_tasks.worker_meeting_v1(text,uuid,uuid,date,text,text,text,integer[])','execute')
      or has_function_privilege(r,'aos_tasks.hq_base_v1()','execute')
      or has_function_privilege(r,'public.aos_hq_research_v1()','execute')<>(r='authenticated')
      or has_function_privilege(r,'public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[])','execute')<>(r='anon')
      then raise exception 'progress ACL'; end if;
  end loop;
  update aos_tasks.policy set kind=kind where owner_uid=auth.uid();
  perform public.aos_task_submit_v1(k,'HOLDINGS',statement_timestamp()+interval '30 seconds');
  receipt := public.aos_task_worker_v1('claim',k,outcome=>'PROGRESS_V1');
  if receipt->>'progress_supported' is distinct from 'true' then raise exception 'missing capability'; end if;
  t := (receipt->>'ticket')::uuid;
  perform public.aos_task_worker_v1('ledger',k,t);
  begin
    perform set_config('request.headers','{}',true);
    perform public.aos_task_worker_v1('progress',k,t,outcome=>'CIO');
    raise exception 'missing key';
  exception when insufficient_privilege then null; end;
  begin
    perform public.aos_task_worker_v1('progress',k,gen_random_uuid(),outcome=>'CIO');
    raise exception 'wrong ticket';
  exception when insufficient_privilege then null; end;
  begin
    perform public.aos_task_worker_v1('progress',k,t,outcome=>'CRO');
    raise exception 'skipped CIO';
  exception when insufficient_privilege then null; end;
  foreach phase in array array['CIO','CRO','AUDITOR','REPORTING'] loop
    perform public.aos_task_worker_v1('progress',k,t,outcome=>phase);
    if public.aos_hq_research_v1()#>>'{tasks,0,phase}' is distinct from phase then raise exception 'role'; end if;
    begin
      perform public.aos_task_worker_v1('progress',k,t,outcome=>phase);
      raise exception 'duplicate';
    exception when insufficient_privilege then null; end;
  end loop;
  update aos_tasks.jobs set phase_at=statement_timestamp()-interval '16 seconds' where request_id=k;
  if public.aos_hq_research_v1()#>'{tasks,0,phase}' is not null then raise exception 'stale'; end if;
  perform public.aos_task_worker_v1('finish',k,t,outcome=>'BLOCKED');
  if public.aos_hq_research_v1()#>'{tasks,0,phase}' is not null then raise exception 'terminal'; end if;
end $$;
rollback;
\ir aos_followup.sql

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

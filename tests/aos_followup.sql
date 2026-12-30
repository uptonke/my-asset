\set ON_ERROR_STOP on
do $$ begin
  if current_database()<>'close_disposable' then raise exception 'disposable only'; end if;
end $$;
\ir ../sql/aos_followup_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
  parent uuid := gen_random_uuid();
  decision uuid := gen_random_uuid();
  child uuid;
  approved uuid := gen_random_uuid();
  approval uuid := gen_random_uuid();
  expiry timestamptz := statement_timestamp()+interval '45 seconds';
  data jsonb;
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_task_followup_v1(uuid,uuid,timestamptz)','execute')<>(r='authenticated')
      or has_table_privilege(r,'aos_tasks.followups','select,insert,update,delete') then raise exception 'followup ACL'; end if;
  end loop;
  update aos_tasks.policy set kind=kind where owner_uid=auth.uid();
  insert into aos_tasks.jobs(request_id,owner_uid,generation,kind,queued_at,started_at,finished_at,status,report)
    select parent,owner_uid,generation,kind,now(),now(),now(),'PARTIAL','private body'
    from aos_tasks.policy where owner_uid=auth.uid() and kind='DAILY';
  begin
    perform public.aos_task_followup_v1(parent,decision,expiry);
    raise exception 'unreviewed';
  exception when insufficient_privilege then null; end;
  perform public.aos_task_review_v1(parent,decision,encode(sha256(convert_to('private body','UTF8')),'hex'),
    'RETURN','CHECK_SOURCE',expiry);
  data := public.aos_task_followup_v1(parent);
  if data->>'state' is distinct from 'RETURNED' or data->>'child_id' is not null
    or data::text ~ 'private|reason|CHECK_SOURCE|sha256|owner_uid' then raise exception 'read'; end if;
  begin
    perform public.aos_task_followup_v1(parent,gen_random_uuid(),expiry);
    raise exception 'wrong decision';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_task_followup_v1(parent,decision,now()-interval '1 minute');
    raise exception 'expired';
  exception when invalid_parameter_value then null; end;
  perform set_config('test.uid','00000000-0000-4000-8000-000000000002',true);
  begin
    perform public.aos_task_followup_v1(parent,decision,expiry);
    raise exception 'nonowner';
  exception when insufficient_privilege then null; end;
  perform set_config('test.uid','00000000-0000-4000-8000-000000000001',true);
  data := public.aos_task_followup_v1(parent,decision,expiry);
  child := (data->>'child_id')::uuid;
  if child is null or child=parent or data->>'child_status' is distinct from 'QUEUED'
    or data->>'kind' is distinct from 'DAILY' or public.aos_task_followup_v1(parent,decision,expiry) is distinct from data
    then raise exception 'duplicate'; end if;
  insert into aos_tasks.jobs(request_id,owner_uid,generation,kind,queued_at,started_at,finished_at,status,report)
    select approved,owner_uid,generation,kind,now(),now(),now(),'DELIVERED','approved body'
    from aos_tasks.policy where owner_uid=auth.uid() and kind='DAILY';
  perform public.aos_task_review_v1(approved,approval,encode(sha256(convert_to('approved body','UTF8')),'hex'),
    'APPROVE',null,expiry);
  begin
    perform public.aos_task_followup_v1(approved,approval,expiry);
    raise exception 'busy duplicate';
  exception when object_in_use then null; end;
  update aos_tasks.jobs set status='BLOCKED',finished_at=now() where request_id=child;
  if public.aos_task_followup_v1(parent)->>'child_status' is distinct from 'BLOCKED' then raise exception 'progress'; end if;
  data := public.aos_task_followup_v1(approved,approval,expiry);
  if data->>'state' is distinct from 'APPROVED' or data->>'child_id' is null or data->>'child_id'=child::text
    then raise exception 'approval'; end if;
  update aos_tasks.jobs set report='changed' where request_id=parent;
  begin
    perform public.aos_task_followup_v1(parent);
    raise exception 'stale report';
  exception when insufficient_privilege then null; end;
  update aos_tasks.jobs set report='private body' where request_id=parent;
  update aos_tasks.policy set kind=kind where owner_uid=auth.uid();
  begin
    perform public.aos_task_followup_v1(parent);
    raise exception 'revoked';
  exception when insufficient_privilege then null; end;
end $$;
rollback;

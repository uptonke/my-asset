\set ON_ERROR_STOP on
\ir ../sql/aos_cloud_tasks_v1.sql

do $$
declare
  role_name text;
begin
  foreach role_name in array array['anon','authenticated','service_role'] loop
    if has_schema_privilege(role_name,'aos_tasks','usage')
       or has_table_privilege(role_name,'aos_tasks.jobs','select')
       or has_function_privilege(role_name,'aos_tasks.claim(uuid)','execute')
       or has_function_privilege(role_name,'aos_tasks.finish(uuid,uuid,text,text)','execute')
       or (role_name <> 'authenticated' and (
         has_function_privilege(role_name,'public.aos_task_submit_v1(uuid,text,timestamptz)','execute')
         or has_function_privilege(role_name,'public.aos_task_read_v1(uuid)','execute'))) then
      raise exception 'unexpected ACL for %', role_name;
    end if;
  end loop;
end $$;

set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  perform public.aos_task_submit_v1(gen_random_uuid(),'DAILY',now()+interval '30 seconds');
  raise exception 'manual access inherited from daily schedule';
exception when insufficient_privilege then null;
end $$;
reset role;
insert into aos_tasks.policy(owner_uid,kind)
select owner_uid,kind from public.price_reader_owner_v105 cross join unnest(array['HOLDINGS','TW_CLOSE','DAILY']) kind;

set role authenticated;
do $$
declare
  k uuid := '10000000-0000-4000-8000-000000000001';
  deadline timestamptz := now()+interval '30 seconds';
  r jsonb;
begin
  begin
    perform public.aos_task_submit_v1(k,'TRADE',deadline);
    raise exception 'unknown action';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_task_submit_v1(k,'HOLDINGS',now()-interval '1 second');
    raise exception 'expired request';
  exception when invalid_parameter_value then null; end;
  r := public.aos_task_submit_v1(k,'HOLDINGS',deadline);
  if r->>'status' is distinct from 'QUEUED' or r is distinct from public.aos_task_submit_v1(k,'HOLDINGS',deadline)
     or r ?| array['ticket','owner_uid','report','generation'] then raise exception 'unsafe duplicate'; end if;
  begin
    perform public.aos_task_submit_v1(k,'TW_CLOSE',deadline);
    raise exception 'rebound request';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_task_submit_v1(gen_random_uuid(),'HOLDINGS',deadline);
    raise exception 'duplicate active task';
  exception when object_in_use then null; end;
end $$;
reset role;
do $$
declare
  k uuid := '10000000-0000-4000-8000-000000000001';
  r jsonb := aos_tasks.claim(k);
  t uuid := (r->>'ticket')::uuid;
begin
  if t is null or r->>'kind' is distinct from 'HOLDINGS' or aos_tasks.claim(k) is not null then
    raise exception 'claim must be exclusive'; end if;
  if aos_tasks.finish(k,gen_random_uuid(),'DELIVERED','synthetic') then raise exception 'wrong ticket'; end if;
  if aos_tasks.finish(k,t,'DELIVERED',null) or aos_tasks.finish(k,t,'BLOCKED','synthetic') then
    raise exception 'inconsistent outcome'; end if;
  if not aos_tasks.finish(k,t,'DELIVERED','synthetic') or aos_tasks.finish(k,t,'DELIVERED','replaced') then
    raise exception 'completion must be final'; end if;
end $$;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  begin
    perform public.aos_task_read_v1('10000000-0000-4000-8000-000000000001');
    raise exception 'foreign reader';
  exception when insufficient_privilege then null; end;
  begin
    perform public.aos_task_submit_v1(gen_random_uuid(),'DAILY',now()+interval '30 seconds');
    raise exception 'foreign dispatch';
  exception when insufficient_privilege then null; end;
end $$;
reset role;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  k uuid := '10000000-0000-4000-8000-000000000001';
  history jsonb := public.aos_task_read_v1();
  detail jsonb := public.aos_task_read_v1(k);
begin
  if jsonb_array_length(history)<>1 or (history->0) ?| array['ticket','report','owner_uid','generation']
    or history->0->>'status' is distinct from 'DELIVERED' or detail->>'report' is distinct from 'synthetic'
    or (detail-'report') is distinct from history->0 or public.aos_task_read_v1(gen_random_uuid()) is not null then
    raise exception 'owner history'; end if;
  perform public.aos_task_submit_v1('10000000-0000-4000-8000-000000000002','TW_CLOSE',now()+interval '30 seconds');
  perform public.aos_task_submit_v1('10000000-0000-4000-8000-000000000003','DAILY',now()+interval '30 seconds');
end $$;
reset role;
do $$
declare
  k uuid := '10000000-0000-4000-8000-000000000002';
  d uuid := '10000000-0000-4000-8000-000000000003';
  t uuid := (aos_tasks.claim(k)->>'ticket')::uuid;
begin
  delete from aos_tasks.policy where kind='TW_CLOSE';
  insert into aos_tasks.policy(owner_uid,kind) select owner_uid,'TW_CLOSE' from public.price_reader_owner_v105;
  if t is null or aos_tasks.finish(k,t,'DELIVERED','stale') or
     public.aos_task_read_v1(k)->>'status' is distinct from 'INTERRUPTED' then
    raise exception 'old claim after regrant'; end if;
  update aos_tasks.jobs set queued_at=now()-interval '16 minutes' where request_id=d;
  if aos_tasks.claim(d) is not null or public.aos_task_read_v1(d)->>'status' is distinct from 'INTERRUPTED' then
    raise exception 'expired queue entry'; end if;
  perform public.aos_task_submit_v1(gen_random_uuid(),'DAILY',now()+interval '30 seconds');
end $$;

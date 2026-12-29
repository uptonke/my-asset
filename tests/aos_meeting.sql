do $$
begin
  if current_database()<>'close_disposable' then raise exception 'disposable only'; end if;
end $$;
\ir ../sql/aos_meeting_v1.sql
begin;
do $$
declare
  r text;
  k uuid := gen_random_uuid();
  t uuid;
  claim jsonb;
  row_data jsonb;
  bad integer[];
begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if has_function_privilege(r,'public.aos_task_meeting_v1(uuid)','execute')<>(r='authenticated')
      or has_function_privilege(r,'public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[])','execute')<>(r='anon')
      or has_function_privilege(r,'aos_tasks.worker_risk_v1(text,uuid,uuid,date,text,text,text)','execute')
      or has_column_privilege(r,'aos_tasks.jobs','meeting_us','select') then raise exception 'meeting ACL'; end if;
  end loop;
  if exists(select from aos_tasks.jobs j where public.aos_task_meeting_v1(j.request_id) is not null)
    then raise exception 'invented history'; end if;
  perform public.aos_task_submit_v1(k,'HOLDINGS',now()+interval '30 seconds');
  claim := public.aos_task_worker_v1('claim',k);
  if claim->'meeting_supported' is distinct from 'true'::jsonb then raise exception 'capability'; end if;
  t := (claim->>'ticket')::uuid;
  perform public.aos_task_worker_v1('ledger',k,t);
  for bad in select a from (values (array[0,1,2]), (array[0,2,1,3]), (array[0,null,2,3]),
      (array[0,1,2,900000000]),(array[0,1,2,3,4])) x(a) loop
    begin
      perform public.aos_task_worker_v1('finish',k,t,null,'DELIVERED','secret','NORMAL',bad);
      raise exception 'invalid trace accepted';
    exception when invalid_parameter_value then null; end;
  end loop;
  if public.aos_task_worker_v1('finish',k,t,null,'DELIVERED','secret','NORMAL',array[0,1,1,3])
      is distinct from 'true'::jsonb then raise exception 'finish'; end if;
  row_data := public.aos_task_meeting_v1(k);
  if row_data is distinct from jsonb_build_object('schema_version','AOS_MEETING_V1','task_id',k,
    'kind','HOLDINGS','day',public.aos_task_read_v1(k)->'day','offsets_us',array[0,1,1,3])
    or public.aos_task_read_v1(k) ? 'meeting_us' then raise exception 'projection'; end if;
  update aos_tasks.policy set rules=rules where owner_uid=auth.uid() and kind='HOLDINGS';
  if public.aos_task_meeting_v1(k) is not null then raise exception 'revoked generation'; end if;
  perform set_config('test.uid','00000000-0000-4000-8000-000000000002',true);
  begin
    perform public.aos_task_meeting_v1(k);
    raise exception 'other owner';
  exception when insufficient_privilege then null; end;
end $$;
rollback;

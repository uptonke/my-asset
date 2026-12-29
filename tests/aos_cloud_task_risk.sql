\ir ../sql/aos_cloud_task_risk_v1.sql
do $$
declare
  role_name text;
  k uuid;
  t uuid;
  d date := (now() at time zone 'Asia/Taipei')::date;
  c record;
  summary jsonb;
  receipt jsonb;
  payload text;
  bad text;
begin
  foreach role_name in array array['anon','authenticated','service_role'] loop
    if has_function_privilege(role_name,'aos_tasks.aos_task_worker_v1(text,uuid,uuid,date,text,text)','execute')
      or has_function_privilege(role_name,'public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text)','execute')<>(role_name='anon')
      or has_function_privilege(role_name,'public.aos_task_read_v1(uuid)','execute')<>(role_name='authenticated')
      or has_column_privilege(role_name,'aos_tasks.jobs','risk_status','select') then
      raise exception 'risk ACL';
    end if;
  end loop;
  if exists(select from jsonb_array_elements(public.aos_task_read_v1()) x
      where x->'risk_status' is distinct from 'null'::jsonb) then raise exception 'legacy risk'; end if;

  for c in select * from (values
    ('HOLDINGS','DELIVERED','ALERT'),('HOLDINGS','DELIVERED','DISABLED'),
    ('DAILY','DELIVERED','NORMAL'),('DAILY','PARTIAL','UNVERIFIED'),
    ('TW_CLOSE','DELIVERED',null),('HOLDINGS','BLOCKED',null),('DAILY','UNAVAILABLE',null)
  ) as cases(kind,state,risk) loop
    k := gen_random_uuid();
    perform public.aos_task_submit_v1(k,c.kind,now()+interval '30 seconds');
    receipt := public.aos_task_worker_v1('claim',k);
    if receipt->'risk_supported' is distinct from 'true'::jsonb then raise exception 'claim capability'; end if;
    t := (receipt->>'ticket')::uuid;
    payload := null;
    if c.state in ('DELIVERED','PARTIAL') then
      payload := 'private synthetic report';
      if c.kind<>'HOLDINGS' then
        perform public.aos_task_worker_v1('batch',k,t,d);
        perform public.aos_task_worker_v1('batch',k,t,d-1);
        if c.kind='DAILY' then perform public.aos_task_worker_v1('morning',k,t); end if;
      end if;
      perform public.aos_task_worker_v1('ledger',k,t);
    end if;
    foreach bad in array array['ALERT:private',case when c.risk is null then 'NORMAL' end] loop
      begin
        perform public.aos_task_worker_v1('finish',k,t,null,c.state,payload,bad);
        raise exception 'invalid risk accepted';
      exception when invalid_parameter_value then null; end;
    end loop;
    if public.aos_task_worker_v1('finish',k,t,null,c.state,payload,c.risk) is distinct from 'true'::jsonb
      then raise exception 'finish not atomic'; end if;
    begin
      perform public.aos_task_worker_v1('finish',k,t,null,c.state,payload,'ALERT');
      raise exception 'ticket reused';
    exception when insufficient_privilege then null; end;
    select x into strict summary from jsonb_array_elements(public.aos_task_read_v1()) x where x->>'request_id'=k::text;
    if summary->'risk_status' is distinct from coalesce(to_jsonb(c.risk),'null'::jsonb)
      or summary->>'status' is distinct from c.state
      or summary - array['request_id','day','kind','queued_at','started_at','finished_at','status','risk_status'] <> '{}'::jsonb
      or public.aos_task_read_v1(k)->>'report' is distinct from payload then raise exception 'risk projection'; end if;
  end loop;
end $$;

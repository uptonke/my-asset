\set ON_ERROR_STOP on
\ir ../sql/aos_cloud_alerts_v1.sql
set test.uid='00000000-0000-4000-8000-000000000002';
set role authenticated;
do $$
begin
  if has_function_privilege('anon','public.aos_task_alerts_v1(text,uuid,jsonb)','execute')
    or has_function_privilege('service_role','public.aos_task_alerts_v1(text,uuid,jsonb)','execute')
    then raise exception 'unexpected grant'; end if;
  perform public.aos_task_alerts_v1('HOLDINGS');
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  v uuid := (public.aos_task_alerts_v1('HOLDINGS')->>'revision')::uuid;
  input jsonb;
  saved jsonb;
  limits jsonb := '{"max_single_pct":0,"max_top_three_pct":100,"max_hhi":0.25,"max_loss_twd_1pct":500}';
begin
  begin
    perform public.aos_task_alerts_v1('TW_CLOSE');
    raise exception 'unsupported kind';
  exception when insufficient_privilege then null; end;
  for input in select value from jsonb_array_elements('[{"max_hhi":1.1},{"max_single_pct":-1},{"max_top_three_pct":101},{"max_loss_twd_1pct":false},{"max_hhi":null},{"owner_uid":1},[]]') loop
    begin
      perform public.aos_task_alerts_v1('HOLDINGS',v,input);
      raise exception 'invalid limits';
    exception when invalid_parameter_value then null; end;
  end loop;
  saved := public.aos_task_alerts_v1('HOLDINGS',v,limits);
  if saved->'limits' is distinct from limits or (saved->>'revision')::uuid=v then raise exception 'save'; end if;
  begin
    perform public.aos_task_alerts_v1('HOLDINGS',v,'{}');
    raise exception 'lost update';
  exception when serialization_failure then null; end;
  v := (saved->>'revision')::uuid;
  saved := public.aos_task_alerts_v1('HOLDINGS',v,'{}');
  if saved->'limits' is distinct from '{}'::jsonb then raise exception 'clear'; end if;
  perform public.aos_task_submit_v1(gen_random_uuid(),'HOLDINGS',now()+interval '30 seconds');
  begin
    perform public.aos_task_alerts_v1('HOLDINGS',(saved->>'revision')::uuid,limits);
    raise exception 'interrupted active task';
  exception when object_in_use then null; end;
end $$;
reset role;
update aos_tasks.policy set rules='{"bands_pct":{"X":[1,90]}}' where kind='DAILY';
set role authenticated;
do $$
declare
  r jsonb := public.aos_task_alerts_v1('DAILY');
begin
  r := public.aos_task_alerts_v1('DAILY',(r->>'revision')::uuid,'{"max_hhi":1}');
  if r->>'bands' is distinct from 'true' or r::text like '%"X"%' then raise exception 'bands'; end if;
end $$;
reset role;

do $$
begin
  if current_database()<>'close_disposable' then raise exception 'disposable only'; end if;
end $$;
\ir ../sql/aos_weekly_compare_v1.sql
begin;
update public.portfolio_db set history_data='[
  {"date":"2026-06-27","assets":10,"valuation":{"old":true}},
  {"date":"2026-07-04","assets":20,"valuation":{"previous":true},"note":"secret"},
  {"date":"2026-07-09","assets":21,"valuation":{"other":true}},
  {"date":"2026-07-11","assets":30,"valuation":{"latest":true}}
]' where id=1;
do $$
declare
  k uuid;
  t uuid;
  d date := (now() at time zone 'Asia/Taipei')::date;
  payload jsonb;
  mode text;
  r text;
begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if has_function_privilege(r,'aos_tasks.aos_task_worker_v1(text,uuid,uuid,date,text,text)','execute')
      or has_column_privilege(r,'aos_tasks.policy','weekly_compare','update') then raise exception 'weekly ACL'; end if;
  end loop;
  foreach mode in array array['OFF','ON','TW_CLOSE','DAILY'] loop
    if mode='ON' then
      update aos_tasks.policy set weekly_compare=true where owner_uid=auth.uid() and kind='HOLDINGS';
    end if;
    k := gen_random_uuid();
    perform public.aos_task_submit_v1(k,case when mode in ('OFF','ON') then 'HOLDINGS' else mode end,now()+interval '30 seconds');
    t := (public.aos_task_worker_v1('claim',k)->>'ticket')::uuid;
    if mode in ('TW_CLOSE','DAILY') then
      perform public.aos_task_worker_v1('batch',k,t,d);
      perform public.aos_task_worker_v1('batch',k,t,d-1);
      if mode='DAILY' then perform public.aos_task_worker_v1('morning',k,t); end if;
    end if;
    payload := public.aos_task_worker_v1('ledger',k,t)->0;
    if payload is null or payload::text ~ 'secret|old|other|2222'
      or payload#>>'{history_data,3,valuation,latest}' is distinct from 'true'
      or (payload ? 'weekly_compare')<>(mode='ON')
      or (payload#>>'{history_data,1,valuation,previous}' is not distinct from 'true')<>(mode='ON')
      then raise exception 'weekly projection'; end if;
    begin
      perform public.aos_task_worker_v1('ledger',k,t);
      raise exception 'replay';
    exception when insufficient_privilege then null; end;
    perform public.aos_task_worker_v1('finish',k,t,null,'BLOCKED');
  end loop;
end $$;
rollback;

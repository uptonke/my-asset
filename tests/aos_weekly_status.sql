\set ON_ERROR_STOP on
do $$ begin
  if current_database() <> 'close_disposable' then raise exception 'disposable only'; end if;
end $$;
alter table public.portfolio_db add column performance_attribution jsonb;
\ir ../sql/aos_weekly_status_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_weekly_status_v1();
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
reset role;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
  day date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  stamp text;
  report_id uuid := gen_random_uuid();
  parent jsonb;
  item jsonb;
  got jsonb;
  cases record;
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_weekly_status_v1()','execute') <> (r='authenticated')
      then raise exception 'ACL'; end if;
  end loop;
  if public.aos_weekly_status_v1() is not null then raise exception 'missing'; end if;
  day := day - ((extract(dow from day)::int + 1) % 7);
  stamp := to_char(statement_timestamp() at time zone 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"');
  parent := jsonb_build_object('version','v1.0','nav_as_of',day,'generated_at',stamp,
    'report_id',report_id,'financial_econometrics',jsonb_build_object('report_id',report_id,
      'research_only',true,'execution_permission',false),
    'ops_metadata',jsonb_build_object('published_at',stamp,'base_generated_at',stamp,
      'research_only',true,'execution_permission',false),
    'aos_weekly_brief',jsonb_build_object('version','AOS_WEEKLY_BRIEF_V1','nav_as_of',day,
      'research_only',true,'execution_permission',false,'body','private','status','DELIVERED',
      'alerts',jsonb_build_object('status','NORMAL','evidence','private')));
  for cases in select * from (values
    ('DELIVERED','NORMAL'),('DELIVERED','ALERT'),('PARTIAL','ALERT_UNVERIFIED'),
    ('PARTIAL','UNVERIFIED')) t(delivery,alert) loop
    item := jsonb_set(parent,'{aos_weekly_brief,status}',to_jsonb(cases.delivery));
    item := jsonb_set(item,'{aos_weekly_brief,alerts,status}',to_jsonb(cases.alert));
    update public.portfolio_db set performance_attribution=item where id=1;
    got := public.aos_weekly_status_v1();
    if got is distinct from jsonb_build_object('version','AOS_WEEKLY_STATUS_V1','weeklyBrief',cases.delivery,
      'weeklyAlert',cases.alert) then raise exception 'projection'; end if;
  end loop;
  foreach item in array array[
    jsonb_set(parent,'{report_id}',to_jsonb(gen_random_uuid())),
    jsonb_set(parent,'{nav_as_of}','"2020-01-01"'),
    jsonb_set(parent,'{aos_weekly_brief,version}','"unknown"'),
    jsonb_set(parent,'{aos_weekly_brief,execution_permission}','true'),
    jsonb_set(parent,'{aos_weekly_brief,status}','"PARTIAL"'),
    jsonb_set(parent,'{aos_weekly_brief,alerts,status}','"private"'),
    jsonb_set(parent,'{ops_metadata,base_generated_at}','"invalid"'),
    parent #- '{aos_weekly_brief,body}', parent #- '{aos_weekly_brief,alerts,evidence}'
  ] loop
    update public.portfolio_db set performance_attribution=item where id=1;
    if public.aos_weekly_status_v1() is not null then raise exception 'invalid accepted'; end if;
  end loop;
  update public.portfolio_db set performance_attribution=jsonb_set(parent,'{ops_metadata,base_generated_at}','"2020-01-01T00:00:00Z"') where id=1;
  if public.aos_weekly_status_v1() is distinct from
    '{"version":"AOS_WEEKLY_STATUS_V1","weeklyBrief":"STALE","weeklyAlert":null}'::jsonb
    then raise exception 'expired'; end if;
  update public.portfolio_db set performance_attribution=parent #- '{aos_weekly_brief,alerts}' where id=1;
  if public.aos_weekly_status_v1() is distinct from
    '{"version":"AOS_WEEKLY_STATUS_V1","weeklyBrief":"DELIVERED","weeklyAlert":null}'::jsonb
    then raise exception 'legacy'; end if;
  update public.portfolio_db set performance_attribution=jsonb_set(performance_attribution,'{aos_weekly_brief,status}','"BLOCKED"') where id=1;
end $$;
set local role authenticated;
do $$ begin
  if public.aos_weekly_status_v1() is distinct from
    '{"version":"AOS_WEEKLY_STATUS_V1","weeklyBrief":"BLOCKED","weeklyAlert":"UNVERIFIED"}'::jsonb
    then raise exception 'blocked'; end if;
end $$;
rollback;

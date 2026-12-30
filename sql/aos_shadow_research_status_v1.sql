begin;
create or replace function public.aos_shadow_research_status_v1()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  uid uuid := auth.uid();
  tel_status text;
  tel_ts timestamptz;
  run_status text;
  run_nav date;
  run_created timestamptz;
  run_count integer := 0;
  reg_count integer := 0;
  out_count integer := 0;
  out_ts timestamptz;
  overall_status text;
begin
  if not exists (select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then
    raise insufficient_privilege;
  end if;

  select status, coalesce(finished_at, started_at)
    into tel_status, tel_ts
    from public.agent_research_telemetry_v1861
   where owner_id = uid and lane = 'SHADOW'
   order by coalesce(finished_at, started_at) desc nulls last
   limit 1;

  select status, nav_date, created_at
    into run_status, run_nav, run_created
    from public.agent_shadow_run_v183
   where owner_id = uid
   order by nav_date desc, created_at desc
   limit 1;

  select count(*)::integer
    into run_count
    from public.agent_shadow_run_v183
   where owner_id = uid;

  select count(*)::integer
    into reg_count
    from public.agent_shadow_registry_v187
   where owner_id = uid;

  select count(*)::integer, max(published_at)
    into out_count, out_ts
    from public.agent_shadow_outcome_v187
   where owner_id = uid;

  if (tel_status is not null and tel_status not in ('PASS','UNCHANGED','BLOCKED','FAILED'))
     or (run_status is not null and run_status not in ('READY','CALLING','PASS','FAIL','UNCONFIRMED')) then
    return null;
  end if;

  if (tel_ts is not null and tel_ts > statement_timestamp() + interval '5 minutes')
     or (run_created is not null and run_created > statement_timestamp() + interval '5 minutes')
     or (out_ts is not null and out_ts > statement_timestamp() + interval '5 minutes')
     or (run_nav is not null and run_nav > (statement_timestamp() at time zone 'Asia/Taipei')::date + 1) then
    return null;
  end if;

  if tel_status is null and run_status is null
     and run_count = 0 and reg_count = 0 and out_count = 0 then
    overall_status := 'EMPTY';
  elsif tel_status in ('BLOCKED','FAILED')
     or run_status in ('FAIL','UNCONFIRMED') then
    overall_status := 'ATTENTION';
  elsif tel_ts is null or statement_timestamp() - tel_ts > interval '192 hours' then
    overall_status := 'STALE';
  else
    overall_status := 'LIVE';
  end if;

  return jsonb_build_object(
    'version', 'AOS_SHADOW_RESEARCH_STATUS_V1',
    'status', overall_status,
    'telemetryStatus', tel_status,
    'telemetryAt', case when tel_ts is null then null else to_char(tel_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end,
    'runStatus', run_status,
    'runNavDate', case when run_nav is null then null else to_char(run_nav, 'YYYY-MM-DD') end,
    'runCount', coalesce(run_count, 0),
    'registeredCount', coalesce(reg_count, 0),
    'outcomeCount', coalesce(out_count, 0),
    'outcomeLatestAt', case when out_ts is null then null else to_char(out_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end
  );
end $$;
revoke all on function public.aos_shadow_research_status_v1() from public, anon, authenticated, service_role;
grant execute on function public.aos_shadow_research_status_v1() to authenticated;
commit;

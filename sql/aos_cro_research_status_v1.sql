begin;
create or replace function public.aos_cro_research_status_v1()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  uid uuid := auth.uid();
  tel_status text;
  tel_ts timestamptz;
  obs_status text;
  obs_ts timestamptz;
  res_status text;
  res_ts timestamptz;
  res_count integer := 0;
  cf_reg_count integer := 0;
  cf_pub_count integer := 0;
  cf_pub_ts timestamptz;
  overall_status text;
begin
  if not exists (select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then
    raise insufficient_privilege;
  end if;

  select status, coalesce(finished_at, started_at)
    into tel_status, tel_ts
    from public.agent_research_telemetry_v1861
   where owner_id = uid and lane = 'TRADE'
   order by coalesce(finished_at, started_at) desc nulls last
   limit 1;

  select status, observed_at
    into obs_status, obs_ts
    from public.cro_trade_observation_v185
   where owner_id = uid
   order by revision desc, observed_at desc
   limit 1;

  select ai_status, registered_at
    into res_status, res_ts
    from public.cro_trade_research_v1856
   where owner_id = uid
   order by registered_at desc, revision desc
   limit 1;

  select count(*)::integer
    into res_count
    from public.cro_trade_research_v1856
   where owner_id = uid;

  select count(*)::integer
    into cf_reg_count
    from public.cro_counterfactual_registry_v172
   where user_id = uid;

  select count(*)::integer, max(published_at)
    into cf_pub_count, cf_pub_ts
    from public.cro_counterfactual_result_v1710
   where user_id = uid;

  if (tel_status is not null and tel_status not in ('PASS','UNCHANGED','BLOCKED','FAILED'))
     or (obs_status is not null and obs_status not in ('BASELINE_ONLY','OBSERVED','NEW_LEDGER_OBSERVATION','NO_CHANGE','UNAVAILABLE'))
     or (res_status is not null and res_status not in ('NOT_REQUESTED','READY','CALLING','PASS','UNCONFIRMED','SKIPPED','BLOCKED')) then
    return null;
  end if;

  if (tel_ts is not null and tel_ts > statement_timestamp() + interval '5 minutes')
     or (obs_ts is not null and obs_ts > statement_timestamp() + interval '5 minutes')
     or (res_ts is not null and res_ts > statement_timestamp() + interval '5 minutes')
     or (cf_pub_ts is not null and cf_pub_ts > statement_timestamp() + interval '5 minutes') then
    return null;
  end if;

  if tel_status is null and obs_status is null and res_status is null
     and res_count = 0 and cf_reg_count = 0 and cf_pub_count = 0 then
    overall_status := 'EMPTY';
  elsif tel_status in ('BLOCKED','FAILED')
     or obs_status = 'UNAVAILABLE'
     or res_status in ('BLOCKED','UNCONFIRMED') then
    overall_status := 'ATTENTION';
  elsif tel_ts is null or statement_timestamp() - tel_ts > interval '48 hours' then
    overall_status := 'STALE';
  else
    overall_status := 'LIVE';
  end if;

  return jsonb_build_object(
    'version', 'AOS_CRO_RESEARCH_STATUS_V1',
    'status', overall_status,
    'tradeTelemetryStatus', tel_status,
    'tradeTelemetryAt', case when tel_ts is null then null else to_char(tel_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end,
    'observationStatus', obs_status,
    'observationAt', case when obs_ts is null then null else to_char(obs_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end,
    'researchStatus', res_status,
    'researchAt', case when res_ts is null then null else to_char(res_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end,
    'researchCount', coalesce(res_count, 0),
    'counterfactualRegistered', coalesce(cf_reg_count, 0),
    'counterfactualPublished', coalesce(cf_pub_count, 0),
    'counterfactualLatestAt', case when cf_pub_ts is null then null else to_char(cf_pub_ts at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') end
  );
end $$;
revoke all on function public.aos_cro_research_status_v1() from public, anon, authenticated, service_role;
grant execute on function public.aos_cro_research_status_v1() to authenticated;
commit;

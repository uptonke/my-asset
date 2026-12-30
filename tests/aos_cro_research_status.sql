\set ON_ERROR_STOP on
do $$ begin
  if current_database() <> 'close_disposable' then raise exception 'disposable only'; end if;
end $$;
create table if not exists public.agent_research_telemetry_v1861 (
  owner_id uuid not null,
  lane text not null,
  mode text,
  run_id text,
  run_attempt integer,
  started_at timestamptz,
  finished_at timestamptz,
  status text,
  reason text
);
create table if not exists public.cro_trade_observation_v185 (
  owner_id uuid not null,
  revision integer not null,
  observed_at timestamptz not null,
  status text not null,
  counts jsonb,
  seen jsonb,
  candidates jsonb
);
create table if not exists public.cro_trade_research_v1856 (
  owner_id uuid not null,
  revision integer not null,
  candidate_id text,
  registered_at timestamptz not null,
  ai_status text not null,
  ai_reason text,
  evidence_rows jsonb,
  scenario jsonb,
  focus_ids jsonb
);
create table if not exists public.cro_counterfactual_registry_v172 (
  user_id uuid not null,
  registered_at timestamptz not null,
  horizon_weeks integer,
  spec jsonb
);
create table if not exists public.cro_counterfactual_result_v1710 (
  user_id uuid not null,
  published_at timestamptz not null,
  horizon_weeks integer,
  result jsonb
);
\ir ../sql/aos_cro_research_status_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_cro_research_status_v1();
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
reset role;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
  owner_uid uuid := '00000000-0000-4000-8000-000000000001';
  other_uid uuid := '00000000-0000-4000-8000-000000000002';
  now_ts timestamptz := date_trunc('second', statement_timestamp() - interval '1 hour');
  got jsonb;
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_cro_research_status_v1()','execute') <> (r='authenticated')
      then raise exception 'ACL'; end if;
  end loop;

  -- EMPTY when no rows exist for owner (even if another user has rows)
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status, reason)
  values (other_uid, 'TRADE', now_ts, now_ts, 'BLOCKED', 'private-other-user');
  got := public.aos_cro_research_status_v1();
  if (got->>'status') <> 'EMPTY' or (got->>'researchCount')::int <> 0 then
    raise exception 'empty mismatch: %', got;
  end if;

  -- LIVE projection strips all private JSONB/text columns
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status, reason)
  values (owner_uid, 'TRADE', now_ts, now_ts, 'PASS', 'secret-reason-do-not-leak');
  insert into public.cro_trade_observation_v185 (owner_id, revision, observed_at, status, counts, seen, candidates)
  values (owner_uid, 1, now_ts - interval '2 hours', 'OBSERVED', '{"secret":1}'::jsonb, '{"ticker":"2330"}'::jsonb, '[{"qty":1000}]'::jsonb);
  insert into public.cro_trade_research_v1856 (owner_id, revision, candidate_id, registered_at, ai_status, ai_reason, evidence_rows, scenario, focus_ids)
  values (owner_uid, 1, 'cand-secret', now_ts - interval '90 minutes', 'NOT_REQUESTED', 'secret-ai', '[{"symbol":"2330"}]'::jsonb, '{"nav":999}'::jsonb, '["x"]'::jsonb);
  insert into public.cro_counterfactual_registry_v172 (user_id, registered_at, horizon_weeks, spec)
  values (owner_uid, now_ts - interval '1 day', 4, '{"ticker":"PRIVATE"}'::jsonb);

  got := public.aos_cro_research_status_v1();
  if (got->>'version') <> 'AOS_CRO_RESEARCH_STATUS_V1'
     or (got->>'status') <> 'LIVE'
     or (got->>'tradeTelemetryStatus') <> 'PASS'
     or (got->>'observationStatus') <> 'OBSERVED'
     or (got->>'researchStatus') <> 'NOT_REQUESTED'
     or (got->>'researchCount')::int <> 1
     or (got->>'counterfactualRegistered')::int <> 1
     or (got->>'counterfactualPublished')::int <> 0
     or (got->>'counterfactualLatestAt') is not null then
    raise exception 'live projection mismatch: %', got;
  end if;
  if got::text ~ '2330|PRIVATE|secret|cand-secret|999' then
    raise exception 'private data leaked: %', got;
  end if;

  -- ATTENTION when trade telemetry is BLOCKED
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'TRADE', now_ts + interval '30 minutes', now_ts + interval '30 minutes', 'BLOCKED');
  if (public.aos_cro_research_status_v1()->>'status') <> 'ATTENTION' then
    raise exception 'attention mismatch';
  end if;

  -- STALE when latest trade telemetry is older than 48h
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid;
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'TRADE', now_ts - interval '72 hours', now_ts - interval '72 hours', 'PASS');
  if (public.aos_cro_research_status_v1()->>'status') <> 'STALE' then
    raise exception 'stale mismatch';
  end if;

  -- Fail closed on unrecognized enum value
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid;
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'TRADE', now_ts, now_ts, 'TAMPERED');
  if public.aos_cro_research_status_v1() is not null then
    raise exception 'invalid status accepted';
  end if;

  -- Restore LIVE and verify authenticated owner succeeds
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid;
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'TRADE', now_ts, now_ts, 'PASS');
  insert into public.cro_counterfactual_result_v1710 (user_id, published_at, horizon_weeks, result)
  values (owner_uid, now_ts - interval '10 minutes', 4, '{"pnl":12345}'::jsonb);
end $$;
set local role authenticated;
do $$
declare got jsonb;
begin
  got := public.aos_cro_research_status_v1();
  if (got->>'status') <> 'LIVE' or (got->>'counterfactualPublished')::int <> 1 or (got->>'counterfactualLatestAt') is null then
    raise exception 'owner authenticated failed: %', got;
  end if;
end $$;
rollback;

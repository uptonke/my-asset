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
create table if not exists public.agent_shadow_run_v183 (
  run_id uuid primary key default gen_random_uuid(),
  owner_id uuid not null,
  nav_date date not null,
  source_hash text,
  policy_version text,
  model text,
  context jsonb,
  status text not null,
  created_at timestamptz not null default clock_timestamp(),
  claimed_at timestamptz,
  audit_request_id uuid,
  selection jsonb,
  reason text
);
create table if not exists public.agent_shadow_registry_v187 (
  run_id uuid primary key,
  owner_id uuid not null,
  registered_at timestamptz not null default clock_timestamp(),
  spec jsonb
);
create table if not exists public.agent_shadow_outcome_v187 (
  run_id uuid not null,
  owner_id uuid not null,
  horizon_weeks integer not null,
  published_at timestamptz not null default clock_timestamp(),
  result jsonb,
  primary key(run_id, horizon_weeks)
);
\ir ../sql/aos_shadow_research_status_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_shadow_research_status_v1();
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
  now_ts timestamptz := date_trunc('second', statement_timestamp() - interval '2 hours');
  nav_day date := (statement_timestamp() at time zone 'Asia/Taipei')::date - 2;
  rid uuid := '11111111-1111-4111-8111-111111111111';
  got jsonb;
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_shadow_research_status_v1()','execute') <> (r='authenticated')
      then raise exception 'ACL'; end if;
  end loop;

  -- EMPTY when owner has no rows (even if another user has rows)
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status, reason)
  values (other_uid, 'SHADOW', now_ts, now_ts, 'BLOCKED', 'other-secret');
  got := public.aos_shadow_research_status_v1();
  if (got->>'status') <> 'EMPTY' or (got->>'runCount')::int <> 0 then
    raise exception 'empty mismatch: %', got;
  end if;

  -- LIVE projection strips all private JSONB/text columns
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status, reason)
  values (owner_uid, 'SHADOW', now_ts, now_ts, 'PASS', 'secret-shadow-reason');
  insert into public.agent_shadow_run_v183 (run_id, owner_id, nav_date, source_hash, policy_version, model, context, status, created_at, selection, reason)
  values (rid, owner_uid, nav_day, repeat('a', 64), 'SHADOW_FIXED_TARGET_V1', 'gemini-secret', '{"ticker":"2330"}'::jsonb, 'PASS', now_ts, '{"weights":{"2330":0.5}}'::jsonb, 'private-reason');
  insert into public.agent_shadow_registry_v187 (run_id, owner_id, registered_at, spec)
  values (rid, owner_uid, now_ts, '{"target":"PRIVATE"}'::jsonb);

  got := public.aos_shadow_research_status_v1();
  if (got->>'version') <> 'AOS_SHADOW_RESEARCH_STATUS_V1'
     or (got->>'status') <> 'LIVE'
     or (got->>'telemetryStatus') <> 'PASS'
     or (got->>'runStatus') <> 'PASS'
     or (got->>'runNavDate') <> to_char(nav_day, 'YYYY-MM-DD')
     or (got->>'runCount')::int <> 1
     or (got->>'registeredCount')::int <> 1
     or (got->>'outcomeCount')::int <> 0
     or (got->>'outcomeLatestAt') is not null then
    raise exception 'live projection mismatch: %', got;
  end if;
  if got::text ~ '2330|PRIVATE|secret|gemini|aaaa' then
    raise exception 'private data leaked: %', got;
  end if;

  -- ATTENTION when shadow run fails
  update public.agent_shadow_run_v183 set status = 'FAIL' where run_id = rid;
  if (public.aos_shadow_research_status_v1()->>'status') <> 'ATTENTION' then
    raise exception 'attention mismatch';
  end if;
  update public.agent_shadow_run_v183 set status = 'PASS' where run_id = rid;

  -- STALE when latest shadow telemetry is older than 192h
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid and lane = 'SHADOW';
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'SHADOW', now_ts - interval '220 hours', now_ts - interval '220 hours', 'PASS');
  if (public.aos_shadow_research_status_v1()->>'status') <> 'STALE' then
    raise exception 'stale mismatch';
  end if;

  -- Fail closed on tampered enum
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid and lane = 'SHADOW';
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'SHADOW', now_ts, now_ts, 'TAMPERED');
  if public.aos_shadow_research_status_v1() is not null then
    raise exception 'tampered status accepted';
  end if;

  -- Restore LIVE with outcome published and test authenticated owner
  delete from public.agent_research_telemetry_v1861 where owner_id = owner_uid and lane = 'SHADOW';
  insert into public.agent_research_telemetry_v1861 (owner_id, lane, started_at, finished_at, status)
  values (owner_uid, 'SHADOW', now_ts, now_ts, 'PASS');
  insert into public.agent_shadow_outcome_v187 (run_id, owner_id, horizon_weeks, published_at, result)
  values (rid, owner_uid, 4, now_ts - interval '15 minutes', '{"alpha":0.04}'::jsonb);
end $$;
set local role authenticated;
do $$
declare got jsonb;
begin
  got := public.aos_shadow_research_status_v1();
  if (got->>'status') <> 'LIVE' or (got->>'outcomeCount')::int <> 1 or (got->>'outcomeLatestAt') is null then
    raise exception 'owner authenticated failed: %', got;
  end if;
end $$;
rollback;

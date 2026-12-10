-- AGENT 1.8.6.1: append-only private script execution receipts.
begin;
create table if not exists public.agent_research_telemetry_v1861 (
 owner_id uuid not null,
 lane text not null check(lane in ('SHADOW','TRADE')),
 mode text not null check((lane='SHADOW' and mode in ('DRY_RUN','LIVE')) or (lane='TRADE' and mode='LIVE')),
 run_id text not null check(run_id ~ '^[0-9]{1,20}$'),
 run_attempt integer not null check(run_attempt between 1 and 1000),
 started_at timestamptz not null,
 finished_at timestamptz not null check(finished_at>=started_at),
 status text not null check(status in ('PASS','SKIPPED','WAITING','BLOCKED','FAILED','UNCHANGED')),
 reason text not null check(reason ~ '^[A-Z0-9_]{1,100}$'),
 health jsonb not null default '{}'::jsonb check(jsonb_typeof(health)='object' and octet_length(health::text)<=4096),
 primary key(owner_id,lane,run_id,run_attempt)
);
alter table public.agent_research_telemetry_v1861 enable row level security;
revoke all on public.agent_research_telemetry_v1861 from public,anon,authenticated,service_role;
grant select on public.agent_research_telemetry_v1861 to authenticated;
grant select,insert on public.agent_research_telemetry_v1861 to service_role;
drop policy if exists research_telemetry_select_own on public.agent_research_telemetry_v1861;
create policy research_telemetry_select_own on public.agent_research_telemetry_v1861 for select to authenticated using ((select auth.uid())=owner_id);
create index if not exists agent_research_telemetry_recent_v1861 on public.agent_research_telemetry_v1861(owner_id,lane,mode,finished_at desc);
commit;
notify pgrst,'reload schema';

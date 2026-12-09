-- Opt-in observation-only research. Do not apply before review.
begin;
create table if not exists public.cro_trade_observation_v185 (
 owner_id uuid not null,
 revision integer not null check(revision>0),
 observed_at timestamptz not null default clock_timestamp(),
 status text not null check(status in ('BASELINE_ONLY','OBSERVED','CORRECTION_REVIEW_REQUIRED')),
 counts jsonb not null check(jsonb_typeof(counts)='object'),
 seen jsonb not null check(jsonb_typeof(seen)='array'),
 candidates jsonb not null check(jsonb_typeof(candidates)='array'),
 source_hash text not null check(source_hash ~ '^[0-9a-f]{64}$'),
 primary key(owner_id,revision)
);
alter table public.cro_trade_observation_v185 enable row level security;
revoke all on public.cro_trade_observation_v185 from public,anon,authenticated,service_role;
grant select,insert on public.cro_trade_observation_v185 to service_role;
grant select on public.cro_trade_observation_v185 to authenticated;
drop policy if exists cro_trade_observation_read_own on public.cro_trade_observation_v185;
create policy cro_trade_observation_read_own on public.cro_trade_observation_v185 for select to authenticated using((select auth.uid())=owner_id);
commit;
notify pgrst,'reload schema';

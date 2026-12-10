-- Optional private single-portfolio allocation prospective archive. No historical backfill.
-- Server timestamp cannot be supplied by service_role. Owners/admins remain trusted.
begin;
create table if not exists public.mc_alloc_prospective_v208 (
  origin date primary key,
  observed_at timestamptz not null,
  recorded_at timestamptz not null default clock_timestamp(),
  payload_sha256 text not null check (payload_sha256 ~ '^[a-f0-9]{64}$'),
  payload text not null check (octet_length(payload) <= 1000000),
  check (origin >= date '2026-12-12' and extract(dow from origin)=6),
  check (observed_at >= ((origin + time '23:59:59') at time zone 'Asia/Taipei')),
  check (recorded_at >= observed_at),
  check (recorded_at < (((origin + 1) + time '23:59:59') at time zone 'Asia/Taipei')),
  check (payload_sha256 = encode(sha256(convert_to(payload,'UTF8')),'hex')),
  check ((payload::jsonb ->> 'protocol') is not distinct from 'MC_ALLOC_SHADOW_V1'),
  check ((payload::jsonb ->> 'origin') is not distinct from origin::text),
  check ((payload::jsonb ->> 'observed_at')::timestamptz is not distinct from observed_at),
  check ((payload::jsonb -> 'lead_weeks') is not distinct from '1'::jsonb),
  check ((payload::jsonb -> 'optimizer_permission') is not distinct from 'false'::jsonb),
  check ((payload::jsonb -> 'research_only') is not distinct from 'true'::jsonb),
  check ((payload::jsonb -> 'execution_permission') is not distinct from 'false'::jsonb),
  check ((payload::jsonb -> 'trade_signal_enabled') is not distinct from 'false'::jsonb)
);
alter table public.mc_alloc_prospective_v208 enable row level security;
revoke all on table public.mc_alloc_prospective_v208 from public, anon, authenticated, service_role;
grant select on table public.mc_alloc_prospective_v208 to service_role;
grant insert (origin, observed_at, payload_sha256, payload) on table public.mc_alloc_prospective_v208 to service_role;
-- No UPDATE, DELETE, TRUNCATE, browser access, or public RPC.
commit;

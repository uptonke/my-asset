-- MC 2.6.16 optional service-only first-capture archive.
-- Install manually after reviewing the target single-portfolio database.
begin;
create table if not exists public.mc_prospective_v2616 (
  origin date primary key,
  observed_at timestamptz not null,
  recorded_at timestamptz not null default clock_timestamp(),
  payload_sha256 text not null check (payload_sha256 ~ '^[a-f0-9]{64}$'),
  payload text not null check (octet_length(payload) <= 1000000),
  check (origin >= date '2026-12-12' and extract(dow from origin)=6),
  check (observed_at >= ((origin + time '23:59:59') at time zone 'Asia/Taipei')),
  check (recorded_at >= observed_at),
  check (recorded_at < (((origin + 1) + time '23:59:59') at time zone 'Asia/Taipei')),
  check ((payload::jsonb ->> 'protocol') is not distinct from 'MC_STATIC_HS_ROLLING52_V1'),
  check ((payload::jsonb ->> 'origin') is not distinct from origin::text),
  check ((payload::jsonb -> 'research_only') is not distinct from 'true'::jsonb),
  check ((payload::jsonb -> 'execution_permission') is not distinct from 'false'::jsonb)
);
alter table public.mc_prospective_v2616 enable row level security;
revoke all on table public.mc_prospective_v2616 from public, anon, authenticated, service_role;
grant select on table public.mc_prospective_v2616 to service_role;
grant insert (origin, observed_at, payload_sha256, payload) on table public.mc_prospective_v2616 to service_role;
-- No UPDATE, DELETE, TRUNCATE, browser grant or public RPC.
commit;

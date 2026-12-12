-- Private service-only diagnostic receipts. Do not expose to anon/authenticated.
begin;
create table if not exists public.nav_capture_diagnostics_v246(
 run_id bigint not null check(run_id>0),
 run_attempt integer not null check(run_attempt>0),
 capture_date date not null,
 recorded_at timestamptz not null default now(),
 result_code text not null check(result_code ~ '^[A-Z][A-Z0-9_]{1,70}$'),
 details jsonb not null check(jsonb_typeof(details)='object' and octet_length(details::text)<=65536),
 primary key(run_id,run_attempt)
);
alter table public.nav_capture_diagnostics_v246 enable row level security;
revoke all on public.nav_capture_diagnostics_v246 from public,anon,authenticated,service_role;
grant select,insert on public.nav_capture_diagnostics_v246 to service_role;
drop policy if exists nav_capture_service_read on public.nav_capture_diagnostics_v246;
create policy nav_capture_service_read on public.nav_capture_diagnostics_v246 for select to service_role using(true);
drop policy if exists nav_capture_service_insert on public.nav_capture_diagnostics_v246;
create policy nav_capture_service_insert on public.nav_capture_diagnostics_v246 for insert to service_role with check(true);
commit;
notify pgrst,'reload schema';

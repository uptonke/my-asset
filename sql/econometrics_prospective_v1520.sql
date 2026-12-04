-- Optional activation; service-role-only research archive. No portfolio writes.
begin;
create table if not exists public.econometrics_prospective_v1520 (
  origin date primary key,
  observed_at timestamptz not null,
  recorded_at timestamptz not null default clock_timestamp(),
  payload_sha256 text not null check (payload_sha256 ~ '^[a-f0-9]{64}$'),
  payload text not null,
  check (observed_at <= recorded_at)
);
alter table public.econometrics_prospective_v1520 enable row level security;
revoke all on public.econometrics_prospective_v1520 from public,anon,authenticated,service_role;
grant select on public.econometrics_prospective_v1520 to service_role;
create or replace function public.archive_econometrics_prospective_v1520(
  p_origin date,p_observed_at timestamptz,p_sha256 text,p_payload text
) returns text language plpgsql security definer set search_path=''
as $$
declare
  stamp timestamptz := clock_timestamp();
  boundary timestamptz;
  parsed jsonb;
  first_row public.econometrics_prospective_v1520%rowtype;
  written integer;
begin
  if p_origin is null or p_origin < date '2026-12-05' or extract(dow from p_origin)<>6
     or p_payload is null or octet_length(p_payload)>2000000 then
    raise exception 'Invalid prospective payload';
  end if;
  boundary := (p_origin::timestamp + interval '23 hours 59 minutes 59 seconds') at time zone 'Asia/Taipei';
  parsed := p_payload::jsonb;
  if p_observed_at is null or p_observed_at<boundary or p_observed_at>stamp
     or stamp>=boundary+interval '7 days' or p_observed_at<stamp-interval '24 hours'
     or p_sha256 is null or encode(sha256(convert_to(p_payload,'UTF8')),'hex') is distinct from p_sha256
     or parsed->>'protocol' is distinct from 'PANEL_FIXED_COEFFICIENTS_1520_V1'
     or parsed->>'research_only' is distinct from 'true'
     or parsed->>'execution_permission' is distinct from 'false'
     or parsed->>'origin' is distinct from p_origin::text
     or (parsed->>'observed_at')::timestamptz is distinct from p_observed_at
     or jsonb_typeof(parsed->'freeze') is distinct from 'object'
     or parsed->'freeze'->>'protocol' is distinct from 'PANEL_FIXED_COEFFICIENTS_1520_V1'
     or parsed->'freeze'->>'signal_weeks' is distinct from '52'
     or parsed->'freeze'->>'followup_weeks' is distinct from '12'
     or coalesce(parsed->>'freeze_sha256','') !~ '^[a-f0-9]{64}$'
     or jsonb_typeof(parsed->'rows') is distinct from 'array'
     or jsonb_array_length(parsed->'rows')=0 then
    raise exception 'Invalid prospective contract';
  end if;
  perform pg_advisory_xact_lock(1520001);
  select * into first_row from public.econometrics_prospective_v1520 order by origin limit 1;
  if found then
    if p_origin<first_row.origin or p_origin>=first_row.origin+448
       or parsed->'freeze' is distinct from first_row.payload::jsonb->'freeze'
       or parsed->>'freeze_sha256' is distinct from first_row.payload::jsonb->>'freeze_sha256' then
      raise exception 'Frozen protocol mismatch';
    end if;
  elsif parsed->'freeze'->>'first_origin' is distinct from p_origin::text then
    raise exception 'Invalid first freeze origin';
  end if;
  insert into public.econometrics_prospective_v1520(origin,observed_at,recorded_at,payload_sha256,payload)
    values(p_origin,p_observed_at,stamp,p_sha256,p_payload) on conflict(origin) do nothing;
  get diagnostics written=row_count;
  return case when written=1 then 'ARCHIVED' else 'WEEK_ALREADY_ARCHIVED' end;
end;
$$;
revoke all on function public.archive_econometrics_prospective_v1520(date,timestamptz,text,text) from public,anon,authenticated;
grant execute on function public.archive_econometrics_prospective_v1520(date,timestamptz,text,text) to service_role;
commit;
notify pgrst,'reload schema';

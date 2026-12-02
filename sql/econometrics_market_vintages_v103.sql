-- Optional explicit installation: independent service-only research archive.
-- No changes to portfolio_db, official NAV, ledger, policies or report RPC.
begin;
create table if not exists public.econometrics_market_vintages (
  vintage_week date primary key,
  observed_at timestamptz not null,
  recorded_at timestamptz not null default clock_timestamp(),
  payload_sha256 text not null check (payload_sha256 ~ '^[a-f0-9]{64}$'),
  payload text not null,
  check (observed_at <= recorded_at),
  check (jsonb_typeof(payload::jsonb) = 'object')
);
alter table public.econometrics_market_vintages enable row level security;
revoke all on public.econometrics_market_vintages from public,anon,authenticated,service_role;
-- Only the privileged workflow can read previously archived vintages.
grant select on public.econometrics_market_vintages to service_role;
create or replace function public.archive_econometrics_market_vintage_v101(
  p_observed_at timestamptz,p_sha256 text,p_payload text
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare
  stamp timestamptz := clock_timestamp();
  wk date := date_trunc('week',stamp at time zone 'UTC')::date;
  written integer;
  parsed jsonb;
  saved public.econometrics_market_vintages%rowtype;
begin
  if p_payload is null or octet_length(p_payload)>8000000 then raise exception 'Invalid archive size'; end if;
  parsed := p_payload::jsonb;
  if p_observed_at is null or p_observed_at>stamp or p_observed_at<stamp-interval '24 hours'
     or p_sha256 is null or p_sha256 !~ '^[a-f0-9]{64}$'
     or jsonb_typeof(parsed) is distinct from 'object'
     or parsed->>'version' is distinct from '1.0.3'
     or parsed->>'research_only' is distinct from 'true'
     or parsed->>'execution_permission' is distinct from 'false'
     or parsed->>'historical_universe_certified' is distinct from 'false'
     or parsed->>'observed_at' is null
     or (parsed->>'observed_at')::timestamptz is distinct from p_observed_at
     or jsonb_typeof(parsed->'rows') is distinct from 'array'
     or jsonb_typeof(parsed->'assets') is distinct from 'array'
     or jsonb_typeof(parsed->'columns') is distinct from 'array'
     or jsonb_array_length(parsed->'rows')=0
     or parsed->'columns' is distinct from '["asset_id","timestamp","raw_price","adjusted_price","fx_rate","price_date","fx_date","local_price_return","twd_price_return","local_total_return_proxy","twd_total_return_proxy","momentum_1m","momentum_3m","momentum_6m","momentum_12m","realized_vol_annual_26w","max_drawdown_52w","market_beta_52w","quality"]'::jsonb
     or encode(sha256(convert_to(p_payload,'UTF8')),'hex') is distinct from p_sha256
     or (parsed - array['version','research_only','execution_permission','historical_universe_certified','observed_at','frequency','columns','assets','rows','timestamps']) <> '{}'::jsonb
  then raise exception 'Invalid econometrics vintage payload'; end if;
  insert into public.econometrics_market_vintages(vintage_week,observed_at,recorded_at,payload_sha256,payload)
  values(wk,p_observed_at,stamp,p_sha256,p_payload) on conflict(vintage_week) do nothing;
  get diagnostics written=row_count;
  select * into strict saved from public.econometrics_market_vintages where vintage_week=wk;
  return jsonb_build_object('status',case when written=1 then 'ARCHIVED' else 'WEEK_ALREADY_ARCHIVED' end,
      'vintage_week',saved.vintage_week,'observed_at',saved.observed_at,'recorded_at',saved.recorded_at,
      'payload_sha256',saved.payload_sha256,
      'vintage_count',(select count(*) from public.econometrics_market_vintages));
end;
$$;
revoke all on function public.archive_econometrics_market_vintage_v101(timestamptz,text,text) from public,anon,authenticated;
grant execute on function public.archive_econometrics_market_vintage_v101(timestamptz,text,jsonb) to service_role;
commit;
notify pgrst,'reload schema';

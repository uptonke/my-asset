\set ON_ERROR_STOP on
\ir ../sql/econometrics_market_vintages_v103.sql
\ir ../sql/econometrics_market_vintages_v103.sql
do $test$
begin
  if has_function_privilege('anon','public.archive_econometrics_market_vintage_v101(timestamptz,text,text)','execute') or
     has_function_privilege('authenticated','public.archive_econometrics_market_vintage_v101(timestamptz,text,text)','execute') or
     not has_function_privilege('service_role','public.archive_econometrics_market_vintage_v101(timestamptz,text,text)','execute') or
     has_table_privilege('authenticated','public.econometrics_market_vintages','select') or
     has_table_privilege('service_role','public.econometrics_market_vintages','update') or
     has_table_privilege('service_role','public.econometrics_market_vintages','insert') then
    raise exception 'Unexpected archive privileges';
  end if;
end;
$test$;
set role service_role;
do $test$
declare
  stamp timestamptz:=clock_timestamp();
  p text;
  h text;
  a jsonb;
  b jsonb;
begin
  p:=jsonb_build_object('version','1.0.3','research_only',true,'execution_permission',false,
     'historical_universe_certified',false,'observed_at',stamp,'frequency','W-SAT',
     'columns','["asset_id","timestamp","raw_price","adjusted_price","fx_rate","price_date","fx_date","local_price_return","twd_price_return","local_total_return_proxy","twd_total_return_proxy","momentum_1m","momentum_3m","momentum_6m","momentum_12m","realized_vol_annual_26w","max_drawdown_52w","market_beta_52w","quality"]'::jsonb,
     'assets','[]'::jsonb,'rows','[["asset:X"]]'::jsonb,'timestamps','[]'::jsonb)::text;
  h:=encode(sha256(convert_to(p,'UTF8')),'hex');
  a:=public.archive_econometrics_market_vintage_v101(stamp,h,p);
  b:=public.archive_econometrics_market_vintage_v101(stamp,h,p);
  if a->>'status' is distinct from 'ARCHIVED' or b->>'status' is distinct from 'WEEK_ALREADY_ARCHIVED' or
     a->>'recorded_at' is distinct from b->>'recorded_at' or a->>'payload_sha256' is distinct from h or
     (b->>'vintage_count')::int<>1 then raise exception 'Archive append/idempotency failed'; end if;
  begin
    perform public.archive_econometrics_market_vintage_v101(stamp,repeat('0',64),p);
    raise exception 'unexpected acceptance';
  exception when raise_exception then
    if sqlerrm='unexpected acceptance' then raise; end if;
  end;
end;
$test$;
reset role;
select 'Econometrics archive integration passed' as result;

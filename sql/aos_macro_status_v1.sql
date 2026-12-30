begin;
create or replace function public.aos_macro_status_v1()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  compass jsonb;
  as_of date;
  updated_ts timestamptz;
  score_val numeric;
  regime_val text;
  label_val text;
  fred_val text;
  yahoo_val text;
  status_val text;
begin
  if not exists (select from public.price_reader_owner_v105 where id=1 and owner_uid=auth.uid()) then
    raise insufficient_privilege;
  end if;
  select macro_meta->'market_compass' into compass from public.portfolio_db where id=1;
  if compass is null or jsonb_typeof(compass) <> 'object' then
    return null;
  end if;
  fred_val := coalesce(compass->>'fred_status', compass#>>'{data_quality,fred_status}');
  yahoo_val := compass#>>'{data_quality,yahoo_status}';
  regime_val := compass->>'regime';
  label_val := compass->>'label';
  if (jsonb_typeof(compass->'version')='string'
      and length(btrim(compass->>'version')) between 1 and 64
      and compass->>'date' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
      and pg_input_is_valid(compass->>'date','date')
      and compass->>'updated_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})$'
      and pg_input_is_valid(compass->>'updated_at','timestamptz')
      and jsonb_typeof(compass->'adjusted_score')='number'
      and regime_val in ('系統性警戒','脆弱 Risk-On / 窄基礎上漲','強勢但窄基礎','偏空防守','觀望','觀望偏多','Risk-on','強勢過熱')
      and label_val in ('系統性危機','偏空防守','觀望','脆弱偏多','Risk-on','強勢過熱')
      and fred_val in ('ON','PARTIAL','OFF')
      and yahoo_val in ('OK','PARTIAL','FAILED')) is not true then
    return null;
  end if;
  as_of := (compass->>'date')::date;
  updated_ts := (compass->>'updated_at')::timestamptz;
  score_val := round((compass->>'adjusted_score')::numeric, 2);
  if score_val < 0 or score_val > 100
     or updated_ts > statement_timestamp() + interval '5 minutes'
     or as_of > (updated_ts at time zone 'Asia/Taipei')::date + 1 then
    return null;
  end if;
  if statement_timestamp() - updated_ts > interval '192 hours'
     or (statement_timestamp() at time zone 'Asia/Taipei')::date >= as_of + 9 then
    status_val := 'STALE';
  elsif fred_val <> 'ON' or yahoo_val <> 'OK' then
    status_val := 'DEGRADED';
  else
    status_val := 'LIVE';
  end if;
  return jsonb_build_object(
    'version', 'AOS_MACRO_STATUS_V1',
    'status', status_val,
    'asOf', to_char(as_of, 'YYYY-MM-DD'),
    'updatedAt', compass->>'updated_at',
    'score', score_val,
    'regime', regime_val,
    'label', label_val,
    'fredStatus', fred_val
  );
end $$;
revoke all on function public.aos_macro_status_v1() from public, anon, authenticated, service_role;
grant execute on function public.aos_macro_status_v1() to authenticated;
commit;

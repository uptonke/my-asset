\set ON_ERROR_STOP on
do $$ begin
  if current_database() <> 'close_disposable' then raise exception 'disposable only'; end if;
end $$;
alter table public.portfolio_db add column if not exists macro_meta jsonb;
\ir ../sql/aos_macro_status_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_macro_status_v1();
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
reset role;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  stamp text := to_char(statement_timestamp() at time zone 'Asia/Taipei','YYYY-MM-DD"T"HH24:MI:SS"+08:00"');
  base_compass jsonb;
  got jsonb;
  bad jsonb;
begin
  foreach r in array array['anon','authenticated','service_role','aos_close_writer'] loop
    if has_function_privilege(r,'public.aos_macro_status_v1()','execute') <> (r='authenticated')
      then raise exception 'ACL'; end if;
  end loop;
  if public.aos_macro_status_v1() is not null then raise exception 'missing'; end if;

  base_compass := jsonb_build_object(
    'version', 'phase3_adjusted_fred_yahoo_v3',
    'date', to_char(today, 'YYYY-MM-DD'),
    'updated_at', stamp,
    'adjusted_score', 56.07,
    'regime', '觀望偏多',
    'label', '脆弱偏多',
    'fred_status', 'ON',
    'data_quality', jsonb_build_object('fred_status', 'ON', 'yahoo_status', 'OK', 'credit_quality', 'FULL'),
    'ai_data_deep_analysis', jsonb_build_object('secret', 'private-portfolio-analysis')
  );
  update public.portfolio_db set macro_meta = jsonb_build_object(
    'market_compass', base_compass,
    'fama_french', jsonb_build_object('alpha', 0.12),
    'corr_matrix', jsonb_build_object('secret', true)
  ) where id=1;

  got := public.aos_macro_status_v1();
  if got is distinct from jsonb_build_object(
    'version', 'AOS_MACRO_STATUS_V1',
    'status', 'LIVE',
    'asOf', to_char(today, 'YYYY-MM-DD'),
    'updatedAt', stamp,
    'score', 56.07,
    'regime', '觀望偏多',
    'label', '脆弱偏多',
    'fredStatus', 'ON'
  ) then raise exception 'live projection mismatch: %', got; end if;

  -- DEGRADED when FRED is PARTIAL/OFF or Yahoo is PARTIAL/FAILED
  update public.portfolio_db set macro_meta = jsonb_build_object(
    'market_compass', jsonb_set(base_compass, '{fred_status}', '"PARTIAL"')
  ) where id=1;
  if (public.aos_macro_status_v1()->>'status') <> 'DEGRADED' then raise exception 'degraded'; end if;

  -- STALE when updated_at is older than 192h
  update public.portfolio_db set macro_meta = jsonb_build_object(
    'market_compass', jsonb_set(
      jsonb_set(base_compass, '{date}', '"2020-01-01"'),
      '{updated_at}', '"2020-01-01T00:30:00+08:00"'
    )
  ) where id=1;
  if (public.aos_macro_status_v1()->>'status') <> 'STALE' then raise exception 'stale'; end if;

  -- Fail closed on invalid/tampered fields
  foreach bad in array array[
    jsonb_set(base_compass, '{regime}', '"private"'),
    jsonb_set(base_compass, '{label}', '"private"'),
    jsonb_set(base_compass, '{adjusted_score}', '150'),
    jsonb_set(base_compass, '{adjusted_score}', '"56.07"'),
    jsonb_set(base_compass, '{fred_status}', '"UNKNOWN"'),
    jsonb_set(base_compass, '{updated_at}', '"invalid"'),
    base_compass - 'date'
  ] loop
    update public.portfolio_db set macro_meta = jsonb_build_object('market_compass', bad) where id=1;
    if public.aos_macro_status_v1() is not null then raise exception 'invalid accepted'; end if;
  end loop;

  -- Authenticated owner succeeds cleanly
  update public.portfolio_db set macro_meta = jsonb_build_object('market_compass', base_compass) where id=1;
end $$;
set local role authenticated;
do $$ begin
  if (public.aos_macro_status_v1()->>'status') <> 'LIVE' then raise exception 'owner authenticated'; end if;
end $$;
rollback;

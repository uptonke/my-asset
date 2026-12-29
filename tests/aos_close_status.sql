\set ON_ERROR_STOP on
\ir ../sql/aos_tw_close_status_v1.sql
do $$
begin
  if has_function_privilege('public','public.aos_tw_close_status_v1()','EXECUTE')
    or has_function_privilege('anon','public.aos_tw_close_status_v1()','EXECUTE')
    or has_function_privilege('aos_close_writer','public.aos_tw_close_status_v1()','EXECUTE')
    or has_function_privilege('service_role','public.aos_tw_close_status_v1()','EXECUTE')
    or not has_function_privilege('authenticated','public.aos_tw_close_status_v1()','EXECUTE') then
    raise exception 'unexpected status rpc access';
  end if;
end $$;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_tw_close_status_v1();
  raise exception 'non-owner status read';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  payload jsonb := public.aos_tw_close_status_v1();
begin
  if payload->>'version' is distinct from 'AOS_TW_CLOSE_STATUS_V1'
    or payload->>'day' is distinct from d::text
    or payload->>'status' not in ('PUBLISHED', 'NO_PUBLICATION')
    or payload->>'pin' !~ '^[0-9a-f]{64}$'
    or jsonb_typeof(payload->'at') is distinct from 'number'
    or payload ? 'archive' or payload ? 'brief' or payload ? 'manifest' then
    raise exception 'unexpected status payload: %', payload;
  end if;
end $$;
reset role;

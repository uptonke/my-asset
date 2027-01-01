\ir ../sql/aos_us_market_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare ny timestamp:=statement_timestamp() at time zone 'America/New_York';
  d date:=ny::date; cal jsonb; data jsonb:=jsonb_build_object('SPX',jsonb_build_array(d,'123.45',repeat('d',64)));
begin
  if ny::time>=time '17:00' and extract(isodow from d)<6 then
    select jsonb_object_agg(x::text,jsonb_build_array(
      to_char((x+time '09:30') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'),
      to_char((x+time '16:00') at time zone 'America/New_York' at time zone 'UTC','HH24:MI')))
      into cal from (select d+n x from generate_series(0,42)n where extract(isodow from d+n)<6)y;
    if aos_close.us_store(d,cal,data)<>1 or public.aos_us_snapshot_v1() is not null then raise exception 'partial'; end if;
    perform aos_close.us_store(d,cal,jsonb_set(data,'{SPX,1}','"999"'));
    if (select observations from aos_close.us_days where day=d) is distinct from data then raise exception 'overwritten'; end if;
    begin
      perform aos_close.us_store(d,cal,jsonb_set(data,'{SPX,0}',to_jsonb(d-1)));
      raise exception 'stale close';
    exception when invalid_parameter_value then null; end;
    delete from aos_close.us_days where day=d;
  end if;
end $$;
do $$
declare today date:=(now() at time zone 'America/New_York')::date;
  d date; c jsonb; b jsonb; h text:=repeat('a',64); t date; id1 uuid;
begin
  select max(today-n) into d from generate_series(1,4) n where extract(isodow from today-n)<6;
  select jsonb_object_agg(to_char(today+n,'YYYY-MM-DD'),array['14:30','21:00']) into c from generate_series(1,39) n
    where extract(isodow from today+n)<6;
  insert into aos_close.us_days(day,calendar,observations,stored_at) values(d,c,jsonb_build_object('SPX',jsonb_build_array(d,'4900.25',h),
    'IXIC',jsonb_build_array(d,'15200',h),'DGS2',jsonb_build_array(d,'4.5',h)),(d+time '18:00') at time zone 'America/New_York');
  if public.aos_us_snapshot_v1()#>>'{quotes,SPX}' is distinct from '4900.25'
    or public.aos_us_snapshot_v1()#>>'{macro,DGS2,1}' is distinct from '4.5'
    or public.aos_us_snapshot_v1()::text like '%'||h||'%' then raise exception 'snapshot'; end if;
  b:=public.aos_evidence_tasks_v2()#>'{bases,SPX}';
  t:=(public.aos_evidence_tasks_v2()#>>'{horizons,5}')::date;
  if t is distinct from (select key::date from jsonb_object_keys(c) key order by key offset 4 limit 1)
    or public.aos_evidence_tasks_v2()#>>'{horizons,20}' is null then raise exception 'calendar'; end if;
  id1:=public.aos_us_register_v1(h,'#4 產業假設','SPX','UP',5,t,b);
  if public.aos_us_register_v1(h,'#4 產業假設','SPX','UP',5,t,b) is distinct from id1 then raise exception 'duplicate'; end if;
  begin
    perform public.aos_us_register_v1(h,'#4 產業假設','SPX','DOWN',5,t,b);
    raise exception 'reversal';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_us_register_v1(h,'#4 產業假設','SPX','UP',5,t+1,b);
    raise exception 'wrong session';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_us_register_v1(h,'#4 產業假設','SPX','UP',5,t,'{}');
    raise exception 'wrong baseline';
  exception when invalid_parameter_value then null; end;
  if has_function_privilege('anon','public.aos_us_snapshot_v1()','execute')
    or has_function_privilege('authenticated','aos_close.us_store(date,jsonb,jsonb)','execute')
    or has_table_privilege('authenticated','aos_close.us_tasks','select')
    or has_function_privilege('aos_close_writer','aos_close.us_settle()','execute') then raise exception 'acl'; end if;
  perform aos_close.us_settle();
  if public.aos_evidence_tasks_v2()#>>'{tasks,0,status}' is distinct from 'PENDING' then raise exception 'early'; end if;
  update aos_close.us_tasks set target=d,created_at=(d-4)::timestamp,baseline=jsonb_build_object('day',d-5,'value','4900');
  perform aos_close.us_settle();
  if public.aos_evidence_tasks_v2()#>>'{tasks,0,status}' is distinct from 'HIT' then raise exception 'hit'; end if;
  update aos_close.us_tasks set status='PENDING',direction='DOWN';
  perform aos_close.us_settle();
  if public.aos_evidence_tasks_v2()#>>'{tasks,0,status}' is distinct from 'MISS' then raise exception 'miss'; end if;
  update aos_close.us_tasks set status='PENDING', baseline=jsonb_build_object('day',d-5,'value','4900.25');
  perform aos_close.us_settle();
  if public.aos_evidence_tasks_v2()#>>'{tasks,0,status}' is distinct from 'FLAT' then raise exception 'flat'; end if;
  update aos_close.us_tasks set status='PENDING',target=d-2;
  perform aos_close.us_settle();
  if public.aos_evidence_tasks_v2()#>>'{tasks,0,status}' is distinct from 'MISSING' then raise exception 'missing'; end if;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000002';
set local role authenticated;
do $$ begin
  perform public.aos_us_snapshot_v1();
  raise exception 'nonowner';
exception when insufficient_privilege then null;
end $$;
rollback;

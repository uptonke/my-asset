\ir ../sql/aos_us_market_v1.sql
\ir ../sql/aos_us_backfill_v1.sql
\ir ../sql/aos_us_fred_cache_v1.sql
\ir ../sql/aos_panel_forecasts_v1.sql
\ir ../sql/aos_research_performance_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare d date:=(statement_timestamp() at time zone 'America/New_York')::date;
  payload bytea:=convert_to('observation_date,DGS2'||chr(10)||(d-21)||',1.23'||chr(10)||(d-2)||',4.85'||chr(10),'UTF8');
begin
  insert into aos_close.context_data(day,source,figures,response) values(d,'DGS2',array[(d-2)::text,'4.85'],payload);
  if not exists(select from aos_close.us_fred_cache('DGS2') where csv='observation_date,DGS2'||chr(10)||(d-2)||',4.85'
    and digest=encode(sha256(payload),'hex')) then raise exception 'cache scope'; end if;
  if exists(select from aos_close.us_fred_cache('CBC')) or exists(select from aos_close.us_fred_cache('DGS10'))
    or has_function_privilege('authenticated','aos_close.us_fred_cache(text)','execute')
    or has_function_privilege('anon','aos_close.us_fred_cache(text)','execute')
    or not has_function_privilege('aos_close_writer','aos_close.us_fred_cache(text)','execute')
    then raise exception 'cache access'; end if;
  update aos_close.context_data set stored_at=statement_timestamp()+interval '1 hour' where source='DGS2';
  if exists(select from aos_close.us_fred_cache('DGS2')) then raise exception 'future receipt'; end if;
end $$;
do $$
declare today date:=(statement_timestamp() at time zone 'America/New_York')::date;
  d date; cal jsonb; data jsonb; h text:=repeat('b',64);
begin
  select max(today-n) into d from generate_series(1,4)n where extract(isodow from today-n)<6;
  select jsonb_object_agg(x::text,jsonb_build_array(
    to_char((x+time '09:30') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'),
    to_char((x+time '16:00') at time zone 'America/New_York' at time zone 'UTC','HH24:MI')))
    into cal from (select d+n x from generate_series(0,42)n where extract(isodow from d+n)<6)y;
  data:=jsonb_build_object('SPX',jsonb_build_array(d,'5000',h),'IXIC',jsonb_build_array(d,'15000',h));
  if aos_close.us_store(d,cal,data)<>2 then raise exception 'count'; end if;
  if public.aos_us_snapshot_v1()->>'day' is distinct from d::text
    then raise exception 'holiday recovery'; end if;
  if (select stored_at from aos_close.us_days where day=d)<>statement_timestamp() then raise exception 'backdated'; end if;
  if exists(select from aos_close.us_complete_days()) then raise exception 'skipped partial'; end if;
  select jsonb_object_agg(k,jsonb_build_array(d,'1',h)) into data from
    unnest(array['SPX','IXIC','VIX','XLK','XLE','XLF','XLV','XLY','XLP','XLI','XLU','XLRE','XLB','XLC','DGS2','DGS10','DTWEXBGS']) k;
  perform aos_close.us_store(d,cal,data);
  if not exists(select from aos_close.us_complete_days() x where x=d) then raise exception 'missing complete'; end if;
  data:=jsonb_build_object('SPX',jsonb_build_array(d,'5000',h),'IXIC',jsonb_build_array(d,'15000',h));
  delete from aos_close.us_days where day=d;
  insert into aos_close.us_days(day,calendar,observations,stored_at)
    values(d,cal,jsonb_build_object('SPX',jsonb_build_array(d,'4900',h)),(d+time '18:00') at time zone 'America/New_York');
  perform aos_close.us_store(d,cal,data);
  perform aos_close.us_store(d,cal,jsonb_set(data,'{IXIC,1}','"1"'));
  if public.aos_us_snapshot_v1()->'quotes' is distinct from '{"SPX":"4900","IXIC":"15000"}'::jsonb
    or (select observations ? 'IXIC' from aos_close.us_days where day=d) then raise exception 'late overwrite'; end if;
  insert into aos_close.us_tasks(owner_uid,case_hash,excerpt,metric,direction,horizon,target,baseline)
    values(current_setting('test.uid')::uuid,h,'#4 recovery','IXIC','UP',1,d,'{"value":"13000"}');
  perform aos_close.us_settle();
  if (select status from aos_close.us_tasks where case_hash=h) is distinct from 'MISSING' then raise exception 'late settlement'; end if;
  begin
    perform aos_close.us_store(d,cal,jsonb_set(data,'{IXIC,0}',to_jsonb(d-1)));
    raise exception 'wrong date';
  exception when invalid_parameter_value then null; end;
  delete from aos_close.us_days where day=d;
  delete from aos_close.us_tasks where case_hash=h;
  if has_function_privilege('authenticated','aos_close.us_complete_days()','execute')
    or not has_function_privilege('aos_close_writer','aos_close.us_complete_days()','execute')
    then raise exception 'backfill acl'; end if;
end $$;
do $$
declare ny timestamp:=statement_timestamp() at time zone 'America/New_York';
  d date:=ny::date; cal jsonb; data jsonb:=jsonb_build_object('SPX',jsonb_build_array(d,'123.45',repeat('d',64)));
begin
  if ny::time>=time '17:00' and extract(isodow from d)<6 then
    select jsonb_object_agg(x::text,jsonb_build_array(
      to_char((x+time '09:30') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'),
      to_char((x+time '16:00') at time zone 'America/New_York' at time zone 'UTC','HH24:MI')))
      into cal from (select d+n x from generate_series(0,42)n where extract(isodow from d+n)<6)y;
    if aos_close.us_store(d,cal,data)<>1 then raise exception 'partial count'; end if;
    if public.aos_us_snapshot_v1() is not null then raise exception 'partial'; end if;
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
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare uid uuid:=auth.uid(); h text:=repeat('a',64); c jsonb; snap jsonb; dates jsonb;
  today date:=(now() at time zone 'America/New_York')::date; d date:=today-3;
  votes jsonb:='[{"model":"a","stance":"FOR"},{"model":"b","stance":"OPEN"},{"model":"c","stance":"AGAINST"}]';
  report jsonb; first_id uuid;
  plans jsonb:='[{"news":"N1","title":"synthetic","sector":"XLE","direction":"UP","price":"100"}]';
  sig text:='public.aos_panel_forecasts_v1(uuid,text,date,jsonb,text,jsonb)';
begin
  if has_function_privilege('authenticated',sig,'execute') or has_function_privilege('anon',sig,'execute')
    or not has_function_privilege('service_role',sig,'execute') or has_function_privilege('anon','public.aos_us_snapshot_v2()','execute')
    then raise exception 'forecast access'; end if;
  select jsonb_object_agg((today+n)::text,array['14:30','21:00']) into c from generate_series(1,39)n
    where extract(isodow from today+n)<6;
  insert into aos_close.us_days(day,calendar,observations,stored_at) values(d,c||jsonb_build_object(d,array['14:30','18:00']),
    jsonb_build_object('SPX',jsonb_build_array(d,'5000',h),'XLE',jsonb_build_array(d,'100',h),'IXIC',jsonb_build_array(d,'10000',h)),
    (d+time '18:00') at time zone 'America/New_York');
  snap:=public.aos_us_snapshot_v2();
  dates:=snap->'horizons';
  if snap->>'close_utc' is distinct from '18:00' then raise exception 'early close'; end if;
  begin
    perform public.aos_panel_forecasts_v1(gen_random_uuid(),h,d,dates,'5000',plans);
    raise exception 'owner';
  exception when insufficient_privilege then null; end;
  begin
    perform public.aos_panel_forecasts_v1(uid,h,d,dates,'5001',plans);
    raise exception 'wrong base';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_panel_forecasts_v1(uid,h,d,jsonb_set(dates,'{5}',dates->'1'),'5000',plans);
    raise exception 'wrong horizon';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_panel_forecasts_v1(uid,h,d,dates,'5000',plans||jsonb_set(plans,'{0,sector}','"XLI"'));
    raise exception 'missing sector base';
  exception when invalid_parameter_value then null; end;
  if exists(select from aos_close.us_tasks where case_hash=h) then raise exception 'partial batch'; end if;
  for i in 1..2 loop
    if public.aos_panel_forecasts_v2(uid,h,d,dates,'5000',plans,votes)<>3 then raise exception 'registration'; end if;
  end loop;
  if (select count(*) from aos_close.us_tasks where case_hash=h and target=(dates->>horizon::text)::date)<>3
    then raise exception 'replay or calendar'; end if;
  begin
    perform public.aos_panel_forecasts_v1(uid,h,d,dates,'5000',jsonb_set(plans,'{0,direction}','"DOWN"'));
    raise exception 'mutable';
  exception when invalid_parameter_value then null; end;
  perform aos_close.us_settle();
  if exists(select from aos_close.us_tasks where status<>'PENDING') then raise exception 'early'; end if;
  update aos_close.us_tasks set target=case horizon when 1 then today-2 when 5 then today-1 else today-4 end;
  insert into aos_close.us_days(day,calendar,observations,stored_at)
    select x,c,jsonb_build_object('SPX',jsonb_build_array(x,'5100',h),'XLE',jsonb_build_array(x,price,h)),
      (x+time '18:00') at time zone 'America/New_York' from (values(today-2,'105'),(today-1,'101'))v(x,price);
  perform aos_close.us_settle();
  if not exists(select from aos_close.us_tasks where horizon=1 and status='HIT' and spread_pp=3 and benchmark_receipt=h)
    or not exists(select from aos_close.us_tasks where horizon=5 and status='MISS' and spread_pp=-1)
    or not exists(select from aos_close.us_tasks where horizon=20 and status='MISSING' and spread_pp is null)
    then raise exception 'relative calculation'; end if;
  if has_function_privilege('authenticated','public.aos_panel_forecasts_v2(uuid,text,date,jsonb,text,jsonb,jsonb)','execute')
    or has_function_privilege('anon','public.aos_research_performance_v1(uuid[])','execute')
    or not has_function_privilege('authenticated','public.aos_research_performance_v1(uuid[])','execute')
    then raise exception 'performance acl'; end if;
  begin
    perform public.aos_panel_forecasts_v2(uid,h,d,dates,'5000',plans,jsonb_set(votes,'{1,stance}','"FOR"'));
    raise exception 'mutable votes';
  exception when invalid_parameter_value then null; end;
  report:=public.aos_research_performance_v1();
  if report->>'unread' is distinct from '3' or not report->'stats' @> '[{"axis":"all","total":3,"hits":1,"misses":1,"missing":1,"mean_pp":1,"cases":1},{"axis":"model","label":"b OPEN","total":3},{"axis":"sector","label":"XLE","total":3}]'
    then raise exception 'performance summary %',report; end if;
  first_id:=(report#>>'{items,0,id}')::uuid;
  perform set_config('test.uid',gen_random_uuid()::text,true);
  begin
    perform public.aos_research_performance_v1(array[first_id]);
    raise exception 'wrong reader';
  exception when insufficient_privilege then null; end;
  perform set_config('test.uid',uid::text,true);
  if public.aos_research_performance_v1()->>'unread'<>'3' then raise exception 'read changed'; end if;
  for i in 1..2 loop
    if public.aos_research_performance_v1(array[first_id])->>'unread'<>'2' then raise exception 'ack'; end if;
  end loop;
  update aos_close.us_days set observations=jsonb_set(observations,'{XLE,1}','"102"');
  perform aos_close.us_settle();
  if not exists(select from aos_close.us_tasks where spread_pp=3) then raise exception 'changed verdict'; end if;
  update aos_close.us_tasks set status='PENDING' where horizon=1;
  perform aos_close.us_settle();
  if not exists(select from aos_close.us_tasks where horizon=1 and status='FLAT' and spread_pp=0) then raise exception 'flat'; end if;
  update aos_close.us_tasks set status='PENDING' where horizon=5;
  update aos_close.us_days set observations=observations-'SPX' where day=today-1;
  perform aos_close.us_settle();
  if not exists(select from aos_close.us_tasks where horizon=5 and status='MISSING' and spread_pp is null) then raise exception 'missing SPX'; end if;
  update aos_close.us_tasks set target=(statement_timestamp() at time zone 'Asia/Taipei')::date-1 where horizon=1;
  if not public.aos_research_performance_v1()->'stats' @> '[{"axis":"yesterday","flat":1,"mean_pp":0},{"axis":"all","flat":1,"missing":2,"mean_pp":0},{"axis":"horizon","label":"5","mean_pp":null}]' then raise exception 'digest'; end if;
  insert into aos_close.us_tasks(owner_uid,case_hash,excerpt,metric,direction,horizon,target,baseline,benchmark,status,spread_pp,checked_at)
    select uid,lpad(i::text,64,'0'),'#4 CIO · N1 · 原油','XLE','DOWN',1,today-6,'{}','{}','HIT',-2,statement_timestamp()
    from generate_series(1,101) i;
  insert into aos_close.us_tasks(owner_uid,case_hash,excerpt,metric,direction,horizon,target,baseline,benchmark)
    values(uid,repeat('c',64),'#4 CIO · N1 · 關稅','XLI','UP',5,today+5,'{}','{}'),
          (uid,repeat('b',64),'#4 人工','SPX','UP',1,today+1,'{}',null),
          (gen_random_uuid(),repeat('d',64),'#4 其他','XLE','UP',1,today+1,'{}','{}');
  report:=public.aos_research_performance_v1();
  if report->>'unread' is distinct from '103' or jsonb_array_length(report->'items')<>50
    or not report->'stats' @> '[{"axis":"all","cases":103,"total":105,"hits":101,"flat":1,"pending":1,"missing":2,"mean_pp":-1.9804},{"axis":"coverage","total":3},{"axis":"event","label":"能源","total":101},{"axis":"event","label":"貿易政策","pending":1}]'
    then raise exception 'full owner history'; end if;
  report:=public.aos_research_performance_v1(array(select (x->>'id')::uuid from jsonb_array_elements(report->'items') x));
  if report->>'unread' is distinct from '53' then raise exception 'page ack'; end if;
end $$;
rollback;

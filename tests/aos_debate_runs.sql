\ir ../sql/aos_debate_runs_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
create table public.aos_morning_brief_v1(brief_date date,completed_at timestamptz,item_count integer,headline text,limited boolean,news_items jsonb);
do $$
declare d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date; uid uuid:=auth.uid(); n bigint; r jsonb; k uuid;
begin
  if has_function_privilege('authenticated','public.aos_debate_reserve_v1(uuid,date,text,text,integer,uuid)','execute')
    or has_function_privilege('anon','public.aos_debate_history_v1(bigint,bigint)','execute')
    or has_function_privilege('authenticated','public.aos_debate_inputs_v1(uuid,uuid)','execute')
    or has_table_privilege('authenticated','aos_close.debate_runs','select') then raise exception 'acl'; end if;
  if public.aos_debate_reserve_v1(uid,d-1,'PANEL','US',1,null)<>'STALE' then raise exception 'day'; end if;
  insert into aos_close.debate_dispatch(day) values(d) returning ticket into k;
  if public.aos_debate_inputs_v1(uid,k) is not null or public.aos_debate_reserve_v1(uid,d,'AUTO','US',1,k)<>'STALE'
    then raise exception 'no evidence'; end if;
  n:=public.aos_debate_reserve_v1(uid,d,'PANEL','US',180000,null)::bigint;
  if public.aos_debate_reserve_v1(uid,d,'GEMINI','SAMPLE',20001,null)<>'DAY' then raise exception 'reservation'; end if;
  if not public.aos_debate_finish_v1(uid,n,50000,'{"preview":{},"result":{}}')
    or public.aos_debate_finish_v1(uid,n,0,null) then raise exception 'immutable'; end if;
  if public.aos_debate_history_v1(null,n) is distinct from '{"preview":{},"result":{}}'::jsonb then raise exception 'history'; end if;
  insert into aos_close.debate_runs(owner_uid,day,kind,source,reserved) values(uid,d,'AUTO','US',100000);
  begin
    insert into aos_close.debate_runs(owner_uid,day,kind,source,reserved) values(uid,d,'AUTO','US',1);
    raise exception 'duplicate auto';
  exception when unique_violation then null; end;
  n:=public.aos_debate_reserve_v1(uid,d,'GEMINI','SAMPLE',50000,null)::bigint;
  if public.aos_debate_reserve_v1(uid,d,'PANEL','US',1,null)<>'DAY' then raise exception 'exact daily'; end if;
  insert into aos_close.debate_runs(owner_uid,day,kind,source,reserved)
    select uid,date_trunc('month',d::timestamp)::date-1,'PANEL','US',200000 from generate_series(1,25);
  r:=public.aos_debate_history_v1();
  if r->>'used'<>'200000' or r->>'month_used'<>'200000' or jsonb_array_length(r->'runs')<>20
    or jsonb_array_length(public.aos_debate_history_v1((r#>>'{runs,19,seq}')::bigint)->'runs')<>8 then raise exception 'period'; end if;
  update aos_close.debate_runs set day=d where day<d;
  if public.aos_debate_reserve_v1(uid,d,'PANEL','US',1,null)<>'MONTH' then raise exception 'month'; end if;
  perform set_config('test.uid',gen_random_uuid()::text,true);
  begin
    perform public.aos_debate_history_v1(null,n);
    raise exception 'owner leak';
  exception when insufficient_privilege then null; end;
end $$;
rollback;
\ir ../sql/aos_debate_status_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
create schema cron;
create table cron.job(jobname text,active boolean);
insert into cron.job values('aos-debate-daily-v1',false);
create table public.aos_morning_brief_v1(brief_date date,completed_at timestamptz,item_count integer,headline text,limited boolean,news_items jsonb);
do $$
declare uid uuid:=auth.uid(); d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date;
  n bigint; r jsonb; seen text;
  weekday date:=d+case extract(isodow from d) when 6 then 2 when 7 then 1 else 0 end;
begin
  r:=public.aos_debate_history_v1();
  if r->>'auto_status' is distinct from 'DISABLED' or r->>'min_auto_reserve_usd_micros' is distinct from '144384'
    then raise exception 'schedule'; end if;
  if has_function_privilege('authenticated','public.aos_debate_progress_v1(uuid,bigint,integer,text,text,integer)','execute')
    or has_function_privilege('anon','public.aos_debate_history_v1(bigint,bigint,bigint)','execute') then raise exception 'acl'; end if;
  update cron.job set active=true;
  if public.aos_debate_history_v1()->'missing_inputs' is distinct from '["MUSE_V2","US_CLOSE"]'::jsonb then raise exception 'missing'; end if;
  if aos_close.debate_status(weekday,144383,144384)->>'auto_reason' is distinct from 'DAY'
    or aos_close.debate_status(weekday,144384,144383)->>'auto_reason' is distinct from 'MONTH'
    or aos_close.debate_status(weekday,144384,144384)->>'auto_status'='BUDGET_EXHAUSTED' then raise exception 'threshold'; end if;
  insert into aos_close.us_days(day,calendar,observations,recovered,recovered_at)
    values(d-3,jsonb_build_object((weekday+1)::text,'[]'::jsonb),'{}','{"SPX":[],"IXIC":[],"XLE":[]}',statement_timestamp());
  if aos_close.debate_status(weekday,144384,144384)->>'auto_reason' is distinct from 'US_HOLIDAY' then raise exception 'holiday'; end if;
  insert into aos_close.debate_runs(owner_uid,day,kind,source,reserved) values(uid,d,'AUTO','US',144384) returning id into n;
  if public.aos_debate_progress_v1(uid,n,2) or not public.aos_debate_progress_v1(uid,n,1)
    or public.aos_debate_progress_v1(uid,n,1) then raise exception 'order'; end if;
  r:=public.aos_debate_history_v1(p_seen_id=>n);
  if r#>>'{runs,0,current_role}' is distinct from 'CIO' or r#>>'{runs,0,seen_at}' is not null or
    r#>>'{runs,0,current_model}' is distinct from 'gemini-helium' then raise exception 'progress'; end if;
  update aos_close.debate_runs set started=statement_timestamp()-interval '5 minutes' where id=n;
  r:=public.aos_debate_history_v1();
  if r->>'auto_status' is distinct from 'UNCONFIRMED' or r#>>'{runs,0,current_role}' is not null
    or r->>'used' is distinct from '144384' then raise exception 'unconfirmed'; end if;
  begin
    perform public.aos_debate_progress_v1(uid,n,1,'TURN','private text',100);
    raise exception 'unsafe';
  exception when invalid_parameter_value then null; end;
  if not public.aos_debate_progress_v1(uid,n,1,'RESPONSE','MAX_TOKENS',100)
    or public.aos_debate_progress_v1(uid,n,2) then raise exception 'terminal'; end if;
  r:=public.aos_debate_history_v1();
  if r#>>'{runs,0,reason}' is distinct from 'MAX_TOKENS' or r->>'used' is distinct from '100'
    or r->>'auto_status' is distinct from 'FAILED' then raise exception 'failure'; end if;
  n:=public.aos_debate_reserve_v1(uid,d,'PANEL','US',100,null)::bigint;
  perform public.aos_debate_finish_v1(uid,n,10,'{"preview":{},"result":{}}');
  perform set_config('test.uid',gen_random_uuid()::text,true);
  begin
    perform public.aos_debate_history_v1(p_seen_id=>n);
    raise exception 'foreign mark';
  exception when insufficient_privilege then null; end;
  perform set_config('test.uid',uid::text,true);
  if public.aos_debate_history_v1()#>>'{runs,0,seen_at}' is not null then raise exception 'implicit mark'; end if;
  seen:=public.aos_debate_history_v1(p_seen_id=>n)#>>'{runs,0,seen_at}';
  if seen is null or public.aos_debate_history_v1(p_seen_id=>n)#>>'{runs,0,seen_at}' is distinct from seen then raise exception 'seen'; end if;
end $$;
rollback;
\ir ../sql/aos_panel_freshness_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date; r jsonb;
begin
  if has_function_privilege('anon','public.aos_panel_fred_v1()','execute')
    or has_function_privilege('authenticated','public.aos_debate_inputs_v2(uuid,uuid)','execute')
    or has_function_privilege('authenticated','aos_close.panel_fred()','execute')
    or public.aos_debate_inputs_v2(auth.uid(),gen_random_uuid()) is not null then raise exception 'freshness ACL'; end if;
  insert into aos_close.context_data(day,source,figures,response) values
    (d,'DGS2',array[(d-4)::text,'3'],'x'),(d-1,'DGS2',array[(d-2)::text,'4.00'],'x'),
    (d,'DGS10',array[(d-2)::text,'5.06'],'x'),(d,'DCOILWTICO',array[(d-14)::text,'80.90'],'x'),
    (d-1,'DTWEXBGS',array[(d-15)::text,'100'],'x');
  insert into aos_close.us_days(day,calendar,observations) values
    (d-2,'{}',jsonb_build_object('DGS2',jsonb_build_array(d-2,'4.0','pin'),'DGS10',jsonb_build_array(d-2,'5.07','pin'))),
    (d-1,'{}',jsonb_build_object('DGS2',jsonb_build_array(d-1,'4.1','pin')));
  update aos_close.us_days set stored_at=statement_timestamp()+interval '1 day' where day=d-1;
  r:=public.aos_panel_fred_v1();
  if r is distinct from jsonb_build_object('DGS2',jsonb_build_array(d-2,'4.0'),'DGS10',jsonb_build_array(d-2,null),
    'DCOILWTICO',jsonb_build_array(d-14,'80.90')) then raise exception 'stale or inconsistent'; end if;
  update aos_close.us_days set stored_at=statement_timestamp() where day=d-1;
  if public.aos_panel_fred_v1()#>>'{DGS2,1}' is distinct from '4.1' then raise exception 'newer US'; end if;
  update aos_close.us_days set recovered=jsonb_build_object('DTWEXBGS',jsonb_build_array(d-3,'105.45','pin')),
    recovered_at=statement_timestamp() where day=d-2;
  if public.aos_panel_fred_v1()#>>'{DTWEXBGS,1}' is distinct from '105.45' then raise exception 'recovery'; end if;
  update aos_close.us_days set recovered_at=statement_timestamp()+interval '1 day' where day=d-2;
  if public.aos_panel_fred_v1() ? 'DTWEXBGS' then raise exception 'future recovery'; end if;
  perform set_config('test.uid',gen_random_uuid()::text,true);
  begin
    perform public.aos_panel_fred_v1();
    raise exception 'other owner';
  exception when insufficient_privilege then null; end;
end $$;
rollback;

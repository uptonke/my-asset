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

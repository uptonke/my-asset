\ir ../sql/aos_evidence_tasks_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
delete from aos_close.reports;
delete from aos_close.context_data;
create temporary table days as select (statement_timestamp() at time zone 'Asia/Taipei')::date-i d,i from generate_series(1,9) i;
insert into aos_close.reports(market_day,status,manifest,manifest_sha256,brief,replay_zip,stored_at)
select d,s,m,encode(sha256(convert_to(m,'UTF8')),'hex'),case when i=6 then 'tamper' else b end,'x',(d+time '17:00') at time zone 'Asia/Taipei'
from days cross join lateral (select case when i=5 then 'NO_PUBLICATION' else 'PUBLISHED' end s,
  '加權指數收盤 '||(101-i)||'.25 點' b) a
cross join lateral (select jsonb_build_object('status',s,'day',d,'task','tw-market-close','report_sha256',encode(sha256(convert_to(b,'UTF8')),'hex'))::text m) x;
insert into aos_close.context_data(day,source,figures,response,stored_at)
select d,'CBC',array['32.000'],'x',(d+time '18:00') at time zone 'Asia/Taipei' from days where i in (1,2);
insert into aos_close.context_data(day,source,figures,response,stored_at)
select d,'BFI82U',array[case when i=4 then '0' else '-123' end,'0','0',case when i=4 then '0' else '-123' end],'x',(d+time '18:00') at time zone 'Asia/Taipei' from days where i in (3,4);
set local role authenticated;
do $$
declare data jsonb:=public.aos_evidence_tasks_v1(); d date:=(data->>'first_day')::date;
  h text:=repeat('a',64); task uuid; base jsonb:=data#>'{bases,TAIEX}';
begin
  if base->>'value' is distinct from '100.25' or data#>>'{bases,CBC,value}' is distinct from '32.000' then raise exception 'base'; end if;
  task:=public.aos_evidence_add_v1(h,'#2 缺乏時序','MANUAL',null,null,null);
  if public.aos_evidence_add_v1(h,'#2 缺乏時序','MANUAL',null,null,null) is distinct from task then raise exception 'duplicate'; end if;
  perform public.aos_evidence_close_v1(task);
  perform public.aos_evidence_add_v1(h,'#4 尚缺指數','TAIEX','UP',d,base);
  begin
    perform public.aos_evidence_add_v1(h,'#4 尚缺指數','TAIEX','DOWN',d,base);
    raise exception 'changed direction';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_evidence_add_v1(h,'#3 待補','TAIEX','UP',d-10,base);
    raise exception 'past target';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_evidence_add_v1(h,'#3 待補','TAIEX','UP',d,'{}');
    raise exception 'fake base';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_evidence_close_v1((select (x->>'id')::uuid from jsonb_array_elements(public.aos_evidence_tasks_v1()->'tasks') x where x->>'metric'='TAIEX'));
    raise exception 'settled without evidence';
  exception when invalid_parameter_value then null; end;
  begin
    perform public.aos_evidence_add_v1(h,'#3 待補','CBC','UP',d+8,data#>'{bases,CBC}');
    raise exception 'horizon';
  exception when invalid_parameter_value then null; end;
  perform public.aos_evidence_add_v1(h,'#3 待補','FOREIGN','UP',d,data#>'{bases,FOREIGN}');
  perform public.aos_evidence_add_v1(h,'#3 待補','CBC','DOWN',d,data#>'{bases,CBC}');
  if jsonb_array_length(public.aos_evidence_tasks_v1()->'tasks')<>4 then raise exception 'history'; end if;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$ begin
  perform public.aos_evidence_tasks_v1();
  raise exception 'non owner';
exception when insufficient_privilege then null;
end $$;
do $$ begin
  perform public.aos_evidence_add_v1(repeat('a',64),'#3 待補','MANUAL',null,null,null);
  raise exception 'non owner write';
exception when insufficient_privilege then null;
end $$;
do $$ begin
  perform public.aos_evidence_close_v1(gen_random_uuid());
  raise exception 'non owner close';
exception when insufficient_privilege then null;
end $$;
reset role;
do $$ begin
  if has_function_privilege('authenticated','aos_close.check_evidence()','EXECUTE')
    or has_function_privilege('anon','public.aos_evidence_tasks_v1()','EXECUTE')
    or has_function_privilege('service_role','public.aos_evidence_add_v1(text,text,text,text,date,jsonb)','EXECUTE')
    or has_table_privilege('authenticated','aos_close.evidence_tasks','SELECT') then raise exception 'acl'; end if;
end $$;
insert into aos_close.evidence_tasks(owner_uid,case_hash,excerpt,metric,direction,target,baseline,created_at)
select '00000000-0000-4000-8000-000000000001',repeat('b',64),'#2 缺乏 '||i,
  case when i in (2,7) then 'CBC' when i in (3,4) then 'FOREIGN' else 'TAIEX' end,
  case when i=3 then 'DOWN' else 'UP' end,d,jsonb_build_object('day',d-1,'value',case when i in (2,7) then '33' when i in (3,4) then '0' else '99' end),
  (d+time '08:59') at time zone 'Asia/Taipei' from days;
update aos_close.reports set stored_at=(market_day+time '08:00') at time zone 'Asia/Taipei' where market_day=(select d from days where i=9);
do $$ begin
  update aos_close.evidence_tasks set created_at=(target+time '09:00') at time zone 'Asia/Taipei' where target is not null;
  raise exception 'late registration';
exception when check_violation then null;
end $$;
update aos_close.reports set stored_at=stored_at+interval '1 day' where market_day=(select d from days where i=8);
create schema cron;
create function cron.schedule(job text, spec text, command text) returns bigint language plpgsql as $$
begin
  if job<>'aos-evidence-close-v1' or spec<>'15,45 8-16 * * *' or command<>'select aos_close.check_evidence()' then
    raise exception 'unexpected schedule';
  end if;
  execute command;
  return 1;
end $$;
\ir ../sql/aos_evidence_schedule_v1.sql
do $$ begin
  if (select count(*) from aos_close.evidence_tasks where checked_at is not null and metric<>'MANUAL')<>9 then
    raise exception 'scheduler';
  end if;
end $$;
update aos_close.context_data set figures[1]='210' where source='BFI82U';
select aos_close.check_evidence();
do $$ begin
  if (select array_agg(status order by i) from aos_close.evidence_tasks join days on target=d)
    is distinct from array['HIT','MISS','HIT','FLAT','CLOSED','MISSING','MISSING','MISSING','MISSING']
    or (select actual from aos_close.evidence_tasks join days on target=d where i=3) is distinct from -123
    or not exists (select from aos_close.evidence_tasks where status='RESOLVED')
    or not exists (select from aos_close.evidence_tasks where status='PENDING')
    then raise exception 'outcome'; end if;
end $$;
rollback;

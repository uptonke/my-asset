\set ON_ERROR_STOP on
create schema auth;
create function auth.uid() returns uuid language sql stable as $$
  select current_setting('test.uid')::uuid
$$;
grant usage on schema auth to authenticated;
create table public.price_reader_owner_v105(id int primary key, owner_uid uuid);
insert into public.price_reader_owner_v105 values (1,'00000000-0000-4000-8000-000000000001');
\ir ../sql/aos_tw_close_read_v1.sql
do $$
begin
  if has_function_privilege('anon','public.aos_tw_close_v1(date)','EXECUTE')
    or has_function_privilege('aos_close_writer','public.aos_tw_close_v1(date)','EXECUTE')
    or has_function_privilege('service_role','public.aos_tw_close_v1(date)','EXECUTE')
    or has_table_privilege('authenticated','aos_close.reports','SELECT') then
    raise exception 'unexpected access';
  end if;
end $$;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_tw_close_v1(current_date);
  raise exception 'non-owner read';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  payload jsonb := public.aos_tw_close_v1(d);
begin
  if payload->>'archive' is distinct from '78' or payload->>'day' is distinct from d::text
    or payload->>'digest' is distinct from encode(sha256('x'::bytea),'hex')
    or public.aos_tw_close_v1(d+1) is not null then raise exception 'owner read'; end if;
end $$;
reset role;
\ir ../sql/aos_debate_close_v1.sql
begin;
do $$
declare
  sample text := E'加權指數收盤 12345.67 點\n其他內容\n上櫃三大法人買賣超 -1,234 元';
  doc text := jsonb_build_object('report_sha256',encode(sha256(convert_to(sample,'UTF8')),'hex'))::text;
begin
  if has_function_privilege('anon','public.aos_debate_close_v1()','EXECUTE')
     or has_function_privilege('service_role','public.aos_debate_close_v1()','EXECUTE') then
    raise exception 'unexpected debate access';
  end if;
  update aos_close.reports set brief=sample,manifest=doc,manifest_sha256=encode(sha256(convert_to(doc,'UTF8')),'hex');
end $$;
set local role authenticated;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_debate_close_v1();
  raise exception 'non-owner debate read';
exception when insufficient_privilege then null;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  if public.aos_debate_close_v1() is distinct from jsonb_build_object(
    'day',(now() at time zone 'Asia/Taipei')::date,'twse','加權指數收盤 12345.67 點','tpex','上櫃三大法人買賣超 -1,234 元')
    then raise exception 'unexpected debate projection'; end if;
end $$;
reset role;
update aos_close.reports set brief=brief || 'x';
do $$
begin
  if public.aos_debate_close_v1() is not null then raise exception 'replaced brief'; end if;
end $$;
rollback;
\ir ../sql/aos_market_context_v1.sql
\ir ../sql/aos_liquidity_v1.sql
\ir ../sql/aos_macro_v1.sql
\ir ../sql/aos_debate_close_v3.sql
\ir ../sql/aos_tw_history_v1.sql
begin;
do $$
declare
  sample text := E'加權指數收盤 12345.67 點\n上櫃三大法人買賣超 -1,234 元';
  doc text := jsonb_build_object('report_sha256',encode(sha256(convert_to(sample,'UTF8')),'hex'))::text;
begin
  update aos_close.reports set market_day=market_day-3,brief=sample,manifest=doc,
    manifest_sha256=encode(sha256(convert_to(doc,'UTF8')),'hex');
  if has_table_privilege('authenticated','aos_close.context_data','SELECT')
    or has_function_privilege('anon','public.aos_debate_close_v2()','EXECUTE')
    or has_function_privilege('authenticated','aos_close.context_store(date,text,text[],bytea)','EXECUTE')
    then raise exception 'context ACL'; end if;
end $$;
set local role aos_close_writer;
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
begin
  begin
    perform aos_close.context_store(d,'BFI82U',array['-10','2','1','0'],'x');
    raise exception 'mismatch accepted';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_VALUES' then raise; end if;
  end;
  begin
    perform aos_close.context_store(d,'OMO',array['1.00','2.00','1.00','3.00','3.00','0.00','9.00'],'x');
    raise exception 'incorrect sign accepted';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_VALUES' then raise; end if;
  end;
  begin
    perform aos_close.context_store(d,'DGS2',array[d::text,'4.00'],'x');
    raise exception 'same-day US close';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_VALUES' then raise; end if;
  end;
  begin
    perform aos_close.context_store(d,'CPI',array[to_char(d,'YYYY-MM-01'),d::text,'120','2.1'],'x');
    raise exception 'unfinished month';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_VALUES' then raise; end if;
  end;
  if aos_close.context_store(d,'DGS2',array[(d-1)::text,'4.00'],'x') <> 'STORED'
    or aos_close.context_store(d,'CHIP',array[d::text,'999.12'],'x') <> 'STORED'
    or aos_close.context_store(d,'EXPORT',array[to_char(d-interval '1 month','YYYY-MM-01'),d::text,'123','-2.3'],'x') <> 'STORED'
    or aos_close.context_store(d,'UNEMP',array[to_char(d-interval '1 month','YYYY-MM-01'),d::text,'3.10'],'x') <> 'STORED'
    or aos_close.context_store(d,'OMO',array['1.00','2.00','-1.00','3.00','3.00','0.00','9.00'],'x') <> 'STORED'
    or aos_close.context_store(d,'CNA_FX',array['12.34'],'y') <> 'STORED'
    or aos_close.context_store(d,'CBC',array['33.050'],'x') <> 'STORED'
    or aos_close.context_store(d,'CBC',array['33.051'],'y') <> 'PRESENT'
    or aos_close.context_store(d,'BFI82U',array['-10','2','1','-7'],'z') <> 'STORED'
    then raise exception 'context delivery'; end if;
end $$;
set local role authenticated;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r jsonb := public.aos_debate_close_v2();
begin
  if r->>'day' is distinct from ((now() at time zone 'Asia/Taipei')::date-3)::text
    or r#>>'{context,DGS2,values,1}' is distinct from '4.00'
    or r#>>'{context,EXPORT,values,3}' is distinct from '-2.3'
    or r#>>'{context,UNEMP,values,2}' is distinct from '3.10'
    or r#>>'{context,CHIP,values,1}' is distinct from '999.12'
    or r#>>'{context,OMO,values,2}' is distinct from '-1.00'
    or r#>>'{context,CNA_FX,values,0}' is distinct from '12.34'
    or r#>>'{context,CBC,values,0}' is distinct from '33.050'
    or r#>>'{context,BFI82U,values,3}' is distinct from '-7'
    or r::text like '%response%' then raise exception 'context projection'; end if;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_debate_close_v2();
  raise exception 'non-owner read';
exception when insufficient_privilege then null;
end $$;
rollback;

begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
delete from aos_close.reports;
create temp table sessions as
select d, row_number() over(order by d) i from (
  select (now() at time zone 'Asia/Taipei')::date - n d from generate_series(1,90) n
  where extract(isodow from (now() at time zone 'Asia/Taipei')::date - n)<=5
  order by d desc limit 32
) days;
insert into aos_close.reports(market_day,status,brief,manifest,manifest_sha256,replay_zip,stored_at)
select d,'PUBLISHED',b,m,encode(sha256(convert_to(m,'UTF8')),'hex'),'x',(d+time '17:00') at time zone 'Asia/Taipei'
from sessions cross join lateral (select '加權指數收盤 '||(100+i%2*10)||E' 點\n上櫃三大法人買賣超 +1,234 元' b) x
cross join lateral (select jsonb_build_object('report_sha256',encode(sha256(convert_to(b,'UTF8')),'hex'))::text m) y;
insert into aos_close.context_data(day,source,figures,response,stored_at)
select d,k,v,'x',(d+time '18:00') at time zone 'Asia/Taipei' from sessions
cross join lateral (values ('CBC',array[case when i%2=1 then '11.000' else '10.000' end]),
('DGS10',array[(d-1)::text,(4+i%2*0.1)::text]),('DGS2',array[(d-1)::text,'0']),
('DCOILWTICO',array[(d-1)::text,(50+i%2*5)::text])) f(k,v);
\ir aos_tw_history.sql
set local role authenticated;
do $$
declare s jsonb := public.aos_debate_close_v3()->'sensitivity';
begin
  if s#>>'{CBC,n}' is distinct from '30' or (s#>'{CBC,beta}') is distinct from '-1'::jsonb
    or (s#>'{DCOILWTICO,beta}') is distinct from '-1'::jsonb
    or (s#>'{DGS10,beta}') is distinct from '-9.5455'::jsonb
    or (s#>'{DGS2,beta}') is distinct from 'null'::jsonb or s#>>'{DGS2,n}' is distinct from '30'
    or s::text like '%figures%' then raise exception 'slope %',s; end if;
end $$;
set local test.uid='00000000-0000-4000-8000-000000000002';
do $$ begin
  perform public.aos_debate_close_v3();
  raise exception 'non-owner';
exception when insufficient_privilege then null;
end $$;
reset role;
set local test.uid='00000000-0000-4000-8000-000000000001';
update aos_close.context_data set stored_at=day+interval '2 days' where source='CBC' and day=(select min(d) from sessions);
update aos_close.context_data set figures[1]=(day-15)::text where source='DGS10';
update aos_close.context_data set figures[2]='0' where source='DCOILWTICO';
do $$
declare s jsonb := public.aos_debate_close_v3()->'sensitivity';
begin
  if s#>>'{CBC,n}' is distinct from '29' or s#>'{CBC,beta}' is distinct from 'null'::jsonb
    or s#>>'{DGS10,n}' is distinct from '0' or s#>>'{DCOILWTICO,n}' is distinct from '0'
    or has_function_privilege('anon','public.aos_debate_close_v3()','EXECUTE')
    or has_function_privilege('service_role','public.aos_debate_close_v3()','EXECUTE')
    then raise exception 'missing %',s; end if;
end $$;
update aos_close.context_data set figures[1]=(day-1)::text where source='DGS10';
update aos_close.context_data set figures[1]=(day-2)::text where source='DGS10'
  and day=(select min(d) from sessions where extract(isodow from d) in (2,3,4,5) and i between 2 and 31);
do $$ begin
  if public.aos_debate_close_v3()#>>'{sensitivity,DGS10,n}' is distinct from '29' then raise exception 'repeated observation'; end if;
end $$;
delete from aos_close.reports where market_day=(select d from sessions where i=10);
update aos_close.reports set brief='tamper' where market_day=(select d from sessions where i=20);
do $$ begin
  if public.aos_debate_close_v3()#>>'{sensitivity,CBC,n}' is distinct from '23' then raise exception 'gap'; end if;
end $$;
rollback;
\ir aos_evidence_tasks.sql
\ir aos_us_market.sql
\ir aos_panel_resume.sql
\ir aos_debate_runs.sql

\set ON_ERROR_STOP on
create table public.portfolio_db(id int primary key, history_data jsonb, ledger_data jsonb);
insert into public.portfolio_db values(1,'[{"date":"2026-01-01","assets":5,"valuation":{},"note":"secret"}]',
  '[{"ticker":"1111","note":"secret"}]'),(2,'[]','[{"ticker":"2222"}]');
create table public.aos_morning_brief_v1(brief_date date, completed_at timestamptz, item_count int, headline text, limited boolean);
\ir ../sql/aos_cloud_daily_v1.sql
create or replace function aos_daily.local_time() returns timestamp language sql as $$
  select (now() at time zone 'Asia/Taipei')::date + current_setting('test.slot')::time
$$;
set test.slot='17:05';
select set_config('request.headers',json_build_object('x-aos-daily-key',repeat('a',64))::text,false);
set role anon;
do $$
begin
  if has_schema_privilege('anon','aos_daily','usage') or
    has_function_privilege('anon','public.aos_daily_latest_v1()','execute') then raise exception 'anon ACL'; end if;
  perform public.aos_daily_worker_v1('claim',(now() at time zone 'Asia/Taipei')::date);
  raise exception 'disabled';
exception when insufficient_privilege then null;
end $$;
reset role;
insert into aos_daily.consent(owner_uid,key_hash) select owner_uid,sha256(convert_to(repeat('a',64),'UTF8'))
from public.price_reader_owner_v105 where id=1;
insert into aos_daily.scopes select agent,field from unnest(array['CIO','CRO','AUDITOR']) agent
cross join unnest(array['positions','transactions']) field;
set role anon;
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  r jsonb;
  t uuid;
begin
  perform set_config('test.slot','17:04',true);
  begin
    perform public.aos_daily_worker_v1('claim',d);
    raise exception 'early';
  exception when insufficient_privilege then null; end;
  perform set_config('test.slot','17:05',true);
  r := public.aos_daily_worker_v1('claim',d);
  t := (r->>'ticket')::uuid;
  if t is null or r->>'slot' is distinct from '1' or
     public.aos_daily_worker_v1('claim',d) ? 'ticket' then raise exception 'claim'; end if;
  if public.aos_daily_worker_v1('batch',d,t,d)->>'archive' is distinct from '78' then raise exception 'batch'; end if;
  if public.aos_daily_worker_v1('finish',d,t,outcome=>'RETRY') is distinct from '"RETRY"'::jsonb then raise exception 'retry'; end if;
  perform set_config('test.slot','18:35',true);
  r := public.aos_daily_worker_v1('claim',d);
  if r->>'slot' is distinct from '2' then raise exception 'slot'; end if;
  begin
    perform public.aos_daily_worker_v1('ledger',d,t);
    raise exception 'old ticket';
  exception when insufficient_privilege then null; end;
  t := (r->>'ticket')::uuid;
  if public.aos_daily_worker_v1('ledger',d,t)->0 is distinct from
      '{"id":1,"ledger_data":[{"ticker":"1111"}],"history_data":[{"date":"2026-01-01","assets":5,"valuation":{}}]}'::jsonb then raise exception 'ledger'; end if;
  perform set_config('test.ticket',t::text,false);
end $$;
reset role;
delete from aos_daily.scopes where agent='CRO' and field='positions';
set role anon;
do $$
begin
  perform public.aos_daily_worker_v1('finish',(now() at time zone 'Asia/Taipei')::date,
    current_setting('test.ticket')::uuid,outcome=>'DELIVERED',body=>'private');
  raise exception 'revoked';
exception when insufficient_privilege then null;
end $$;
reset role;
insert into aos_daily.scopes values('CRO','positions');
set role anon;
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
begin
  if public.aos_daily_worker_v1('claim',d)->>'status' is distinct from 'INTERRUPTED' then
    raise exception 'regrant revived old ticket';
  end if;
end $$;
reset role;
truncate aos_daily.runs;
set test.slot='18:35';
set role anon;
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  t uuid;
begin
  perform set_config('request.headers','{}',true);
  begin
    perform public.aos_daily_worker_v1('claim',d);
    raise exception 'missing key';
  exception when insufficient_privilege then null; end;
  perform set_config('request.headers',json_build_object('x-aos-daily-key',repeat('a',64))::text,true);
  t := (public.aos_daily_worker_v1('claim',d)->>'ticket')::uuid;
  perform public.aos_daily_worker_v1('ledger',d,t);
  begin
    perform public.aos_daily_worker_v1('ledger',d,t);
    raise exception 'duplicate read';
  exception when insufficient_privilege then null; end;
  perform public.aos_daily_worker_v1('finish',d,t,outcome=>'DELIVERED',body=>'synthetic');
  if public.aos_daily_worker_v1('claim',d) is distinct from '{"status":"DELIVERED"}'::jsonb then
    raise exception 'duplicate publication';
  end if;
end $$;
reset role;
set role authenticated;
set test.uid='00000000-0000-4000-8000-000000000002';
do $$
begin
  perform public.aos_daily_latest_v1();
  raise exception 'non-owner read';
exception when insufficient_privilege then null;
end $$;
set test.uid='00000000-0000-4000-8000-000000000001';
do $$
begin
  if public.aos_daily_latest_v1()->>'report' is distinct from 'synthetic'
    or has_schema_privilege('authenticated','aos_daily','usage') then raise exception 'owner'; end if;
end $$;
reset role;

begin;
set local test.slot='17:05';
do $$
declare
  scope_row record;
  d date := (now() at time zone 'Asia/Taipei')::date;
  t uuid;
  op text;
begin
  if current_database()<>'close_disposable' then raise exception 'disposable database required'; end if;
  if (select count(*) from aos_daily.scopes)<>6 then raise exception 'incomplete scope fixture'; end if;
  for scope_row in select agent,field from aos_daily.scopes loop
    delete from aos_daily.runs;
    t := (public.aos_daily_worker_v1('claim',d)->>'ticket')::uuid;
    if t is null then raise exception 'missing initial ticket'; end if;
    delete from aos_daily.scopes where agent=scope_row.agent and field=scope_row.field;
    foreach op in array array['claim','batch','morning','ledger','finish'] loop
      begin
        perform public.aos_daily_worker_v1(op,d,t,d,'BLOCKED');
        raise exception 'revoked scope accepted %',op;
      exception when insufficient_privilege then null; end;
    end loop;
    insert into aos_daily.scopes values(scope_row.agent,scope_row.field);
    begin
      perform public.aos_daily_worker_v1('ledger',d,t);
      raise exception 'old ticket read after regrant';
    exception when insufficient_privilege then null; end;
    if public.aos_daily_worker_v1('claim',d) is distinct from '{"status":"INTERRUPTED"}'::jsonb
      or exists(select from aos_daily.runs where ledger_read or report is not null) then
      raise exception 'regrant resumed or published work';
    end if;
  end loop;
end $$;
rollback;

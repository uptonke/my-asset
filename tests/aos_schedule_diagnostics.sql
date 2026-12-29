do $$
declare
  r record;
begin
  select * into strict r from schedule_readback;
  if r.daily_state is distinct from 'RETRY_PENDING' or
     r.cron_issues is distinct from '{"aos-close-primary-v1":"failed","aos-close-retry-v1":"MULTIPLE","aos-daily-primary-v1":"NO_RECORD"}'::jsonb
    then raise exception 'primary failure, duplicate dispatch or not-due retry'; end if;
  perform set_config('test.slot','18:36',true);
  select * into strict r from schedule_readback;
  if r.daily_state is distinct from 'RETRY_UNCONFIRMED' or
     r.cron_issues->>'aos-daily-retry-v1' is distinct from 'NO_RECORD' then raise exception 'missing retry'; end if;
  insert into aos_daily.runs(owner_uid,day,slot,generation,started,status,report)
    select owner_uid,day,2,generation,day+time '18:35','DELIVERED','private fixture' from aos_daily.runs;
  select * into strict r from schedule_readback;
  if r.daily_state is distinct from 'RETRY_DELIVERED' or r.daily_reports<>1 or to_jsonb(r)::text like '%private fixture%'
    then raise exception 'recovered'; end if;
  update aos_daily.runs set status='PARTIAL' where slot=2;
  if (select daily_state from schedule_readback) is distinct from 'RETRY_PARTIAL' then raise exception 'partial'; end if;
  update aos_daily.runs set status='DELIVERED',report='private fixture' where slot=1;
  if (select daily_state from schedule_readback) is distinct from 'DUPLICATE_REPORT' then raise exception 'duplicate'; end if;
  delete from aos_daily.runs where slot=2;
  if (select daily_state from schedule_readback) is distinct from 'DELIVERED' then raise exception 'single delivery'; end if;
  update aos_daily.runs set status='RUNNING',report=null;
  if (select daily_state from schedule_readback) is distinct from 'INTERRUPTED' then raise exception 'stale run'; end if;
  update cron.job set active=false where jobname='aos-morning-check-v1';
  if (select cron_issues->>'aos-morning-check-v1' from schedule_readback) is distinct from 'DISABLED'
    then raise exception 'disabled'; end if;
  delete from aos_close.reports where market_day=aos_daily.local_time()::date;
  delete from public.aos_morning_brief_v1;
  delete from aos_daily.runs;
  select * into strict r from schedule_readback;
  if r.morning_state is distinct from 'MISSING' or r.close_state is distinct from 'CLOSE_UNCONFIRMED'
    or r.daily_state is distinct from 'NO_DAILY_RECORD' then raise exception 'missing outputs'; end if;
end $$;
rollback;

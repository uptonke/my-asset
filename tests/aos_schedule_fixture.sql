begin;
do $$ begin
  if current_database()<>'close_disposable' then raise exception 'disposable database required'; end if;
end $$;
set test.slot='18:29';
create schema morning_private;
create table morning_private.attempts(attempted_at timestamptz, operation text, outcome text);
create table cron.job(jobid int generated always as identity, jobname text, schedule text, active boolean);
insert into cron.job(jobname,schedule,active) select name,schedule,true from cron.jobs;
create table cron.job_run_details(runid int generated always as identity, jobid int, start_time timestamptz, status text);
insert into cron.job_run_details(jobid,start_time,status)
  select jobid,(aos_daily.local_time()::date+time '18:00') at time zone 'Asia/Taipei',
    case when jobname='aos-close-primary-v1' then 'failed' else 'succeeded' end
  from cron.job where jobname not in ('aos-daily-retry-v1','aos-daily-primary-v1');
insert into cron.job_run_details(jobid,start_time,status)
  select r.jobid,r.start_time,r.status from cron.job_run_details r join cron.job using(jobid)
  where jobname='aos-close-retry-v1';
delete from aos_daily.runs;
insert into aos_daily.runs(owner_uid,day,slot,generation,started,status)
  select owner_uid,aos_daily.local_time()::date,1,gen_random_uuid(),aos_daily.local_time()::date+time '17:05','RETRY'
  from public.price_reader_owner_v105 where id=1;

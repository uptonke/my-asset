with params as (
  select (statement_timestamp() at time zone 'Asia/Taipei')::date as day
), slots(jobname,due,expected) as (
  values ('aos-morning-check-v1',time '09:15','15 1 * * *'),
         ('aos-close-primary-v1',time '16:30','30 8 * * *'),
         ('aos-daily-primary-v1',time '17:05','5 9 * * *'),
         ('aos-close-retry-v1',time '18:00','0 10 * * *'),
         ('aos-daily-retry-v1',time '18:35','35 10 * * *')
), checks as (
  select s.jobname,s.due,j.active,j.schedule=s.expected as schedule_matches,
    count(r.runid) as runs,
    min(r.start_time) at time zone 'Asia/Taipei' as first_start,
    case when count(r.runid)>1 then 'MULTIPLE'
         when count(r.runid)=1 then min(r.status)
         when statement_timestamp() < ((p.day+s.due) at time zone 'Asia/Taipei') then 'NOT_DUE'
         else 'NO_RECORD' end as cron_state
  from params p cross join slots s
  left join cron.job j on j.jobname=s.jobname
  left join cron.job_run_details r on r.jobid=j.jobid
    and r.start_time >= (p.day::timestamp at time zone 'Asia/Taipei')
    and r.start_time < ((p.day+1)::timestamp at time zone 'Asia/Taipei')
  group by p.day,s.jobname,s.due,s.expected,j.active,j.schedule
), daily as (
  select r.slot,r.started,
    case when r.status='RUNNING' and aos_daily.local_time()>=r.started+interval '15 minutes'
         then 'INTERRUPTED' else r.status end as status,
    r.report is not null as stored
  from params p join aos_daily.runs r on r.day=p.day
  join public.price_reader_owner_v105 o on o.id=1 and r.owner_uid=o.owner_uid
)
select p.day, statement_timestamp() at time zone 'Asia/Taipei' as checked_at,
  (select jsonb_agg(to_jsonb(c) order by c.due) from checks c) as cron,
  (select jsonb_agg(jsonb_build_array(a.attempted_at at time zone 'Asia/Taipei',a.operation,a.outcome)
    order by a.attempted_at) from morning_private.attempts a
    where (a.attempted_at at time zone 'Asia/Taipei')::date=p.day) as morning_attempts,
  exists(select from public.aos_morning_brief_v1 where brief_date=p.day) as morning_stored,
  (select jsonb_build_array(status,stored_at at time zone 'Asia/Taipei') from aos_close.reports
    where market_day=p.day) as market_close,
  (select jsonb_agg(to_jsonb(d) order by slot) from daily d) as daily_slots,
  (select count(*) from daily where stored) as daily_reports
from params p;

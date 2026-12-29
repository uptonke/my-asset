with params as (
  select aos_daily.local_time()::date as day, aos_daily.local_time() as checked_at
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
         when p.checked_at < p.day+s.due then 'NOT_DUE'
         else 'NO_RECORD' end as cron_state
  from params p cross join slots s
  left join cron.job j on j.jobname=s.jobname
  left join cron.job_run_details r on r.jobid=j.jobid
    and r.start_time >= (p.day::timestamp at time zone 'Asia/Taipei')
    and r.start_time < ((p.day+1)::timestamp at time zone 'Asia/Taipei')
  group by p.day,p.checked_at,s.jobname,s.due,s.expected,j.active,j.schedule
), issues as (
  select jobname,case
    when active is null then 'JOB_MISSING'
    when not active then 'DISABLED'
    when not schedule_matches then 'SCHEDULE_CHANGED'
    when cron_state not in ('succeeded','NOT_DUE') then cron_state
  end as reason
  from checks
), daily as (
  select r.slot,r.started,
    case when r.status='RUNNING' and aos_daily.local_time()>=r.started+interval '15 minutes'
         then 'INTERRUPTED' else r.status end as status,
    r.report is not null as stored
  from params p join aos_daily.runs r on r.day=p.day
  join public.price_reader_owner_v105 o on o.id=1 and r.owner_uid=o.owner_uid
)
select p.day,p.checked_at,
  (select coalesce(jsonb_object_agg(jobname,reason),'{}'::jsonb) from issues where reason is not null) as cron_issues,
  case
    when exists(select from public.aos_morning_brief_v1 where brief_date=p.day) then 'PRESENT'
    when p.checked_at<p.day+time '09:15' then 'BEFORE_CHECK'
    else 'MISSING'
  end as morning_state,
  case
    when market.status is not null then market.status
    when p.checked_at<p.day+time '16:30' then 'NOT_DUE'
    when p.checked_at<p.day+time '18:00' then 'AWAITING_CLOSE'
    else 'CLOSE_UNCONFIRMED'
  end as close_state,
  case
    when (select count(*) from daily where stored)>1 then 'DUPLICATE_REPORT'
    when exists(select from daily where stored<>(status in ('DELIVERED','PARTIAL'))) then 'INCONSISTENT'
    when last_run.slot=2 and exists(select from daily where slot=1 and status='RETRY')
      then 'RETRY_'||last_run.status
    when last_run.slot=2 then 'SECOND_SLOT_'||last_run.status
    when last_run.status='RETRY' then
      case when p.checked_at<p.day+time '18:35' then 'RETRY_PENDING' else 'RETRY_UNCONFIRMED' end
    when last_run.slot=1 then last_run.status
    when p.checked_at<p.day+time '17:05' then 'NOT_DUE'
    when market.status='NO_PUBLICATION' then 'NO_PUBLICATION'
    else 'NO_DAILY_RECORD'
  end as daily_state,
  (select jsonb_agg(to_jsonb(c) order by c.due) from checks c) as cron,
  (select jsonb_agg(jsonb_build_array(a.attempted_at at time zone 'Asia/Taipei',a.operation,a.outcome)
    order by a.attempted_at) from morning_private.attempts a
    where (a.attempted_at at time zone 'Asia/Taipei')::date=p.day) as morning_attempts,
  exists(select from public.aos_morning_brief_v1 where brief_date=p.day) as morning_stored,
  case when market.status is not null then jsonb_build_array(market.status,market.stored_at at time zone 'Asia/Taipei') end as market_close,
  (select jsonb_agg(to_jsonb(d) order by slot) from daily d) as daily_slots,
  (select count(*) from daily where stored) as daily_reports
from params p
left join aos_close.reports market on market.market_day=p.day
left join (select slot,status from daily order by slot desc limit 1) last_run on true;

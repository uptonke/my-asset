begin;
alter table aos_tasks.policy add column weekly_compare boolean not null default false
  check (not weekly_compare or kind='HOLDINGS');

create or replace function aos_tasks.aos_task_worker_v1(action text,request_id uuid,ticket uuid default null,
  target date default null,outcome text default null,body text default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  secret text := current_setting('request.headers',true)::jsonb->>'x-aos-task-key';
  job aos_tasks.jobs;
  receipt jsonb;
  day date;
  news public.aos_morning_brief_v1;
  weekly boolean;
begin
  if secret is null or secret !~ '^[0-9a-f]{64}$' then raise insufficient_privilege; end if;
  perform 1 from aos_tasks.worker_key where key_hash=sha256(convert_to(secret,'UTF8')) for share;
  if not found then raise insufficient_privilege; end if;
  if action='claim' then
    receipt := aos_tasks.claim($2);
    if receipt is null then return 'null'::jsonb; end if;
    return receipt || (select jsonb_build_object('rules',case when p.kind<>'TW_CLOSE' then p.rules end)
      from aos_tasks.jobs j join aos_tasks.policy p using(owner_uid,kind,generation) where j.request_id=$2);
  end if;
  if not aos_tasks.lock_policy($2) then raise insufficient_privilege; end if;
  select j.* into job from aos_tasks.jobs j where j.request_id=$2 and j.ticket=$3 and j.status='RUNNING' for update;
  if not found then raise insufficient_privilege; end if;
  select h.day into day from aos_tasks.history h where h.request_id=$2 and h.status='RUNNING';
  if not found then raise insufficient_privilege; end if;
  if action='finish' then
    if outcome in ('DELIVERED','PARTIAL') and not job.ledger_read then raise insufficient_privilege; end if;
    return to_jsonb(aos_tasks.finish($2,$3,$5,$6));
  elsif action='batch' and job.kind in ('TW_CLOSE','DAILY') and
    ((cardinality(job.batch_days)=0 and target=day) or
     (cardinality(job.batch_days)=1 and target between day-14 and day-1)) then
    select jsonb_build_object('day',market_day,'pin',manifest_sha256,'digest',archive_sha256,
      'archive',encode(replay_zip,'hex')) into receipt from aos_close.reports
      where market_day=target and stored_at<=statement_timestamp() and status='PUBLISHED';
    if not found then return 'null'::jsonb; end if;
    update aos_tasks.jobs j set batch_days=array_append(j.batch_days,target) where j.request_id=$2;
    return receipt;
  elsif action='morning' and job.kind='DAILY' and cardinality(job.batch_days)=2 and not job.morning_read then
    update aos_tasks.jobs j set morning_read=true where j.request_id=$2;
    select * into news from public.aos_morning_brief_v1 where brief_date<=day
      and completed_at<=statement_timestamp() order by brief_date desc limit 1;
    if not found then return 'null'::jsonb; end if;
    if news.brief_date<day then return jsonb_build_object('expired',news.brief_date); end if;
    return jsonb_build_object('version','AOS_MACRO_BRIEF_V1','date',news.brief_date,
      'at',floor(extract(epoch from news.completed_at)*1000)::bigint,'count',news.item_count,
      'headline',news.headline,'limited',news.limited);
  elsif action='ledger' and not job.ledger_read and (job.kind='HOLDINGS' or
    (cardinality(job.batch_days)=2 and (job.kind='TW_CLOSE' or job.morning_read))) then
    update aos_tasks.jobs j set ledger_read=true where j.request_id=$2;
    select p.weekly_compare into strict weekly from aos_tasks.policy p
      where p.owner_uid=job.owner_uid and p.kind=job.kind and p.generation=job.generation;
    return (select jsonb_build_array(jsonb_build_object('id',p.id,
      'history_data',(select jsonb_agg(jsonb_build_object('date',h->'date','assets',h->'assets',
        'valuation',case when h->>'date'=latest or
          (weekly and h->>'date'=(latest::date-7)::text) then h->'valuation' end) order by n)
        from (select h,n,max(h->>'date') over () as latest
          from jsonb_array_elements(p.history_data::jsonb) with ordinality as items(h,n)) history),
      'ledger_data',(select jsonb_agg((select jsonb_object_agg(k,v) from jsonb_each(item) as fields(k,v)
        where k in ('date','type','ticker','shares','category','totalCashFlow','subscription')) order by n)
        from jsonb_array_elements(p.ledger_data::jsonb) with ordinality as items(item,n)))
        || case when weekly then '{"weekly_compare":true}'::jsonb else '{}'::jsonb end)
      from public.portfolio_db p where p.id=1);
  end if;
  raise insufficient_privilege;
end $$;
revoke all on function aos_tasks.aos_task_worker_v1(text,uuid,uuid,date,text,text)
  from public,anon,authenticated,service_role;
commit;

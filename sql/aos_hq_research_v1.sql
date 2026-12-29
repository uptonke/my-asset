begin;
create function public.aos_hq_research_v1() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
  stamp timestamp := aos_daily.local_time();
  daily jsonb;
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then
    raise insufficient_privilege;
  end if;
  select jsonb_build_object('day',r.day,'status',case
      when r.status='RUNNING' and stamp>=r.started+interval '15 minutes' then 'INTERRUPTED'
      else r.status end)
    into daily from aos_daily.runs r join aos_daily.consent c using(owner_uid,generation)
    where r.owner_uid=uid and r.day<=stamp::date and r.started<=stamp
      and (select count(*) from aos_daily.scopes)=6
    order by r.day desc,r.slot desc limit 1;
  return (
    with recent as materialized (
      select h.request_id,h.kind,h.day,h.queued_at,h.started_at,h.finished_at,h.status,
             j.risk_status,j.meeting_us,j.report
      from aos_tasks.history h join aos_tasks.jobs j using(request_id,owner_uid,kind)
      join aos_tasks.policy p on p.owner_uid=j.owner_uid and p.kind=j.kind and p.generation=j.generation
      where j.owner_uid=uid order by h.queued_at desc,h.request_id limit 20
    ), projected as (
      select t.request_id,t.queued_at,
        jsonb_build_object('request_id',t.request_id,'kind',t.kind,'day',t.day,'queued_at',t.queued_at,
          'started_at',t.started_at,'finished_at',t.finished_at,'status',t.status,'risk_status',t.risk_status) as task,
        case when t.status in ('DELIVERED','PARTIAL') and t.report is not null and
          (r.task_id is null or (r.owner_uid=uid and r.report_sha256=encode(sha256(convert_to(t.report,'UTF8')),'hex')))
          then jsonb_build_object('task_id',t.request_id,'state',case r.decision
            when 'APPROVE' then 'APPROVED' when 'RETURN' then 'RETURNED' else 'AWAITING_REVIEW' end)
        end as review,
        case when t.meeting_us is not null and t.status in ('DELIVERED','PARTIAL') then
          jsonb_build_object('schema_version','AOS_MEETING_V1','task_id',t.request_id,
            'day',t.day,'kind',t.kind,'offsets_us',t.meeting_us)
        end as meeting
      from recent t left join aos_tasks.reviews r on r.task_id=t.request_id
    )
    select jsonb_build_object('version','AOS_HQ_RESEARCH_V1','daily',daily,
      'tasks',coalesce(jsonb_agg(task order by queued_at desc,request_id),'[]'::jsonb),
      'reviews',coalesce(jsonb_agg(review order by queued_at desc,request_id) filter(where review is not null),'[]'::jsonb),
      'meetings',coalesce(jsonb_agg(meeting order by queued_at desc,request_id) filter(where meeting is not null),'[]'::jsonb))
    from projected
  );
end $$;
revoke all on function public.aos_hq_research_v1() from public,anon,authenticated,service_role;
grant execute on function public.aos_hq_research_v1() to authenticated;
commit;

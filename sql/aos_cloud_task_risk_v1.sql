begin;
alter table aos_tasks.jobs add column risk_status text check (
  risk_status is null or (kind in ('HOLDINGS','DAILY') and status in ('DELIVERED','PARTIAL')
    and risk_status in ('ALERT','NORMAL','DISABLED','UNVERIFIED'))
);

alter function public.aos_task_worker_v1(text,uuid,uuid,date,text,text) set schema aos_tasks;
revoke all on function aos_tasks.aos_task_worker_v1(text,uuid,uuid,date,text,text)
  from public,anon,authenticated,service_role;

create function public.aos_task_worker_v1(action text,request_id uuid,ticket uuid default null,
  target date default null,outcome text default null,body text default null,risk_status text default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  result jsonb;
  needs_risk boolean;
begin
  result := aos_tasks.aos_task_worker_v1($1,$2,$3,$4,$5,$6);
  if $7 is not null and ($1 is distinct from 'finish' or $7 not in ('ALERT','NORMAL','DISABLED','UNVERIFIED')) then
    raise invalid_parameter_value;
  end if;
  if $1='claim' and jsonb_typeof(result)='object' then
    return result || '{"risk_supported":true}'::jsonb;
  end if;
  if $1='finish' and result='true'::jsonb then
    select j.kind in ('HOLDINGS','DAILY') and j.status in ('DELIVERED','PARTIAL')
      into strict needs_risk from aos_tasks.jobs j where j.request_id=$2;
    if needs_risk is distinct from ($7 is not null) then raise invalid_parameter_value; end if;
    if needs_risk then
      update aos_tasks.jobs j set risk_status=$7 where j.request_id=$2;
    end if;
  end if;
  return result;
end $$;
revoke all on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text)
  from public,anon,authenticated,service_role;
grant execute on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text) to anon;

create or replace function public.aos_task_read_v1(request_id uuid default null) returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then
    raise insufficient_privilege;
  end if;
  if $1 is not null then
    return (select (to_jsonb(h)-'owner_uid') || jsonb_build_object('report',j.report)
      from aos_tasks.history h join aos_tasks.jobs j using(request_id)
      where h.owner_uid=uid and h.request_id=$1);
  end if;
  return (select coalesce(jsonb_agg(to_jsonb(r) order by r.queued_at desc,r.request_id),'[]'::jsonb)
    from (select h.request_id,h.kind,h.day,h.queued_at,h.started_at,h.finished_at,h.status,j.risk_status
      from aos_tasks.history h join aos_tasks.jobs j using(request_id)
      where h.owner_uid=uid order by h.queued_at desc,h.request_id limit 20) r);
end $$;
commit;

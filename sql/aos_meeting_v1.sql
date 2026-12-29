begin;
alter table aos_tasks.jobs add column meeting_us integer[] check (
  meeting_us is null or (status in ('DELIVERED','PARTIAL') and array_dims(meeting_us)='[1:4]'
    and cardinality(meeting_us)=4 and array_position(meeting_us,null) is null
    and meeting_us[1]=0 and meeting_us[2]>=0 and meeting_us[3]>=meeting_us[2]
    and meeting_us[4]>=meeting_us[3] and meeting_us[4]<900000000)
);

alter function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text) rename to worker_risk_v1;
alter function public.worker_risk_v1(text,uuid,uuid,date,text,text,text) set schema aos_tasks;
revoke all on function aos_tasks.worker_risk_v1(text,uuid,uuid,date,text,text,text)
  from public,anon,authenticated,service_role;

create function public.aos_task_worker_v1(action text,request_id uuid,ticket uuid default null,
  target date default null,outcome text default null,body text default null,risk_status text default null,
  meeting_us integer[] default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  result jsonb;
begin
  result := aos_tasks.worker_risk_v1($1,$2,$3,$4,$5,$6,$7);
  if $8 is not null then
    if $1 is distinct from 'finish' or result is distinct from 'true'::jsonb or $5 not in ('DELIVERED','PARTIAL') then
      raise invalid_parameter_value;
    end if;
    begin
      update aos_tasks.jobs j set meeting_us=$8 where j.request_id=$2;
    exception when check_violation or array_subscript_error then raise invalid_parameter_value;
    end;
  end if;
  if $1='claim' and jsonb_typeof(result)='object' then
    return result || '{"meeting_supported":true}'::jsonb;
  end if;
  return result;
end $$;
revoke all on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[])
  from public,anon,authenticated,service_role;
grant execute on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[]) to anon;

create function public.aos_task_meeting_v1(task_id uuid) returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then
    raise insufficient_privilege;
  end if;
  return (select jsonb_build_object('schema_version','AOS_MEETING_V1','task_id',j.request_id,
      'day',h.day,'kind',j.kind,'offsets_us',j.meeting_us)
    from aos_tasks.jobs j join aos_tasks.history h using(request_id)
    join aos_tasks.policy p on p.owner_uid=j.owner_uid and p.kind=j.kind and p.generation=j.generation
    where j.request_id=$1 and j.owner_uid=uid and h.status in ('DELIVERED','PARTIAL') and j.meeting_us is not null);
end $$;
revoke all on function public.aos_task_meeting_v1(uuid) from public,anon,authenticated,service_role;
grant execute on function public.aos_task_meeting_v1(uuid) to authenticated;
commit;

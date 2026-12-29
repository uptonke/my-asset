begin;
alter table aos_tasks.jobs
  add column role_phase text check (role_phase in ('CIO','CRO','AUDITOR','REPORTING')),
  add column phase_at timestamptz;

alter function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[]) rename to worker_meeting_v1;
alter function public.worker_meeting_v1(text,uuid,uuid,date,text,text,text,integer[]) set schema aos_tasks;
revoke all on function aos_tasks.worker_meeting_v1(text,uuid,uuid,date,text,text,text,integer[])
  from public,anon,authenticated,service_role;

create function public.aos_task_worker_v1(action text,request_id uuid,ticket uuid default null,
  target date default null,outcome text default null,body text default null,risk_status text default null,
  meeting_us integer[] default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  secret text;
  receipt jsonb;
begin
  if $1='progress' then
    secret := current_setting('request.headers',true)::jsonb->>'x-aos-task-key';
    if secret is null or secret !~ '^[0-9a-f]{64}$' then raise insufficient_privilege; end if;
    perform 1 from aos_tasks.worker_key where key_hash=sha256(convert_to(secret,'UTF8')) for share;
    if not found then raise insufficient_privilege; end if;
    if not aos_tasks.lock_policy($2) then raise insufficient_privilege; end if;
    if $4 is not null or $6 is not null or $7 is not null or $8 is not null then raise invalid_parameter_value; end if;
    update aos_tasks.jobs j set role_phase=$5,phase_at=statement_timestamp()
      from aos_tasks.history h
      where j.request_id=$2 and j.ticket=$3 and j.ledger_read and j.kind in ('HOLDINGS','DAILY')
        and h.request_id=j.request_id and h.status='RUNNING' and j.status='RUNNING'
        and $5=case coalesce(j.role_phase,'') when '' then 'CIO' when 'CIO' then 'CRO'
          when 'CRO' then 'AUDITOR' when 'AUDITOR' then 'REPORTING' end;
    if not found then raise insufficient_privilege; end if;
    return 'true'::jsonb;
  end if;
  receipt := aos_tasks.worker_meeting_v1($1,$2,$3,$4,$5,$6,$7,$8);
  if $1='claim' and $5='PROGRESS_V1' and receipt->>'kind' in ('HOLDINGS','DAILY') then
    return receipt || '{"progress_supported":true}'::jsonb;
  end if;
  if $1='finish' and receipt='true'::jsonb then
    update aos_tasks.jobs j set role_phase=null,phase_at=null where j.request_id=$2 and j.role_phase is not null;
  end if;
  return receipt;
end $$;
revoke all on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[])
  from public,anon,authenticated,service_role;
grant execute on function public.aos_task_worker_v1(text,uuid,uuid,date,text,text,text,integer[]) to anon;

alter function public.aos_hq_research_v1() rename to hq_base_v1;
alter function public.hq_base_v1() set schema aos_tasks;
revoke all on function aos_tasks.hq_base_v1() from public,anon,authenticated,service_role;

create function public.aos_hq_research_v1() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  snapshot jsonb := aos_tasks.hq_base_v1();
begin
  return jsonb_set(snapshot,'{tasks}',coalesce((
    select jsonb_agg(case when j.role_phase is null then t.item
      else t.item || jsonb_build_object('phase',j.role_phase) end order by t.ord)
    from jsonb_array_elements(snapshot->'tasks') with ordinality t(item,ord)
    left join aos_tasks.jobs j on j.request_id=(t.item->>'request_id')::uuid
      and t.item->>'status'='RUNNING' and j.owner_uid=auth.uid() and j.kind in ('HOLDINGS','DAILY')
      and j.phase_at > statement_timestamp()-interval '15 seconds'
  ),'[]'::jsonb));
end $$;
revoke all on function public.aos_hq_research_v1() from public,anon,authenticated,service_role;
grant execute on function public.aos_hq_research_v1() to authenticated;
commit;

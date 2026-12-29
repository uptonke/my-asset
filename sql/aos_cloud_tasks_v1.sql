begin;
create schema aos_tasks;
revoke all on schema aos_tasks from public, anon, authenticated, service_role;

create table aos_tasks.policy (
  owner_uid uuid not null,
  kind text not null check (kind in ('HOLDINGS','TW_CLOSE','DAILY')),
  generation uuid not null default gen_random_uuid(),
  primary key (owner_uid,kind)
);

create table aos_tasks.jobs (
  request_id uuid primary key,
  owner_uid uuid not null,
  generation uuid not null,
  kind text not null check (kind in ('HOLDINGS','TW_CLOSE','DAILY')),
  queued_at timestamptz not null,
  started_at timestamptz,
  finished_at timestamptz,
  ticket uuid,
  status text not null default 'QUEUED' check (status in ('QUEUED','RUNNING','DELIVERED','PARTIAL','BLOCKED','UNAVAILABLE')),
  report text,
  check ((status in ('DELIVERED','PARTIAL')) = (report is not null))
);
create index jobs_history on aos_tasks.jobs(owner_uid,queued_at desc,request_id);
alter table aos_tasks.policy enable row level security;
alter table aos_tasks.jobs enable row level security;

create function aos_tasks.rotate() returns trigger language plpgsql set search_path='' as $$
begin
  new.generation := gen_random_uuid();
  return new;
end $$;
create trigger rotate before insert or update on aos_tasks.policy for each row execute function aos_tasks.rotate();

create view aos_tasks.history as
select j.request_id,j.owner_uid,j.kind,j.queued_at,j.started_at,j.finished_at,
  (j.queued_at at time zone 'Asia/Taipei')::date as day,
  case when j.status in ('QUEUED','RUNNING') and (
    p.generation is distinct from j.generation or
    (j.queued_at at time zone 'Asia/Taipei')::date <> (statement_timestamp() at time zone 'Asia/Taipei')::date or
    statement_timestamp() >= coalesce(j.started_at,j.queued_at) + interval '15 minutes'
  ) then 'INTERRUPTED' else j.status end as status
from aos_tasks.jobs j left join aos_tasks.policy p using(owner_uid,kind);

create function public.aos_task_read_v1(request_id uuid default null) returns jsonb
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
  return (select coalesce(jsonb_agg(to_jsonb(r)-'owner_uid' order by r.queued_at desc,r.request_id),'[]'::jsonb)
    from (select * from aos_tasks.history h where h.owner_uid=uid order by h.queued_at desc,h.request_id limit 20) r);
end $$;

create function public.aos_task_submit_v1(request_id uuid,kind text,expires_at timestamptz) returns jsonb
language plpgsql security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
  token uuid;
  prior aos_tasks.history;
begin
  if $1 is null or $1::text !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab]' or
     $2 is null or $2 not in ('HOLDINGS','TW_CLOSE','DAILY') or $3 is null then
    raise invalid_parameter_value;
  end if;
  select p.generation into token from aos_tasks.policy p join public.price_reader_owner_v105 o
    on o.id=1 and o.owner_uid=p.owner_uid
    where p.owner_uid=uid and p.kind=$2 for update of p for share of o;
  if not found then raise insufficient_privilege; end if;
  if $3 <= clock_timestamp() or $3 > statement_timestamp()+interval '60 seconds' then
    raise invalid_parameter_value;
  end if;
  select h.* into prior from aos_tasks.history h where h.request_id=$1 and h.owner_uid=uid;
  if found then
    if prior.kind<>$2 then raise invalid_parameter_value; end if;
    return to_jsonb(prior)-'owner_uid';
  end if;
  if exists(select from aos_tasks.history h where h.owner_uid=uid and h.kind=$2 and h.status in ('QUEUED','RUNNING')) then
    raise object_in_use;
  end if;
  insert into aos_tasks.jobs(request_id,owner_uid,generation,kind,queued_at)
    values($1,uid,token,$2,statement_timestamp());
  return (select to_jsonb(h)-'owner_uid' from aos_tasks.history h where h.request_id=$1);
end $$;

create function aos_tasks.lock_policy(request_id uuid) returns boolean
language plpgsql set search_path='' as $$
begin
  perform 1 from aos_tasks.jobs j join aos_tasks.policy p using(owner_uid,kind,generation)
    join public.price_reader_owner_v105 o on o.id=1 and o.owner_uid=j.owner_uid
    where j.request_id=$1 for share of p,o;
  return found;
end $$;

create function aos_tasks.claim(request_id uuid) returns jsonb
language plpgsql set search_path='' as $$
declare
  receipt jsonb;
begin
  if not aos_tasks.lock_policy($1) then return null; end if;
  update aos_tasks.jobs j set started_at=statement_timestamp(),ticket=gen_random_uuid(),status='RUNNING'
  from aos_tasks.history h
  where j.request_id=$1 and h.request_id=j.request_id and h.status='QUEUED' and j.status='QUEUED'
  returning jsonb_build_object('ticket',j.ticket,'kind',j.kind,'day',h.day) into receipt;
  return receipt;
end $$;

create function aos_tasks.finish(request_id uuid,ticket uuid,outcome text,body text) returns boolean
language plpgsql set search_path='' as $$
begin
  if not aos_tasks.lock_policy($1) then return false; end if;
  update aos_tasks.jobs j set status=$3,report=$4,finished_at=statement_timestamp(),ticket=null
  from aos_tasks.history h
  where j.request_id=$1 and h.request_id=j.request_id and h.status='RUNNING' and j.status='RUNNING'
    and j.ticket=$2 and (($3 in ('BLOCKED','UNAVAILABLE') and $4 is null) or
      (($3='DELIVERED' or ($3='PARTIAL' and j.kind='DAILY')) and octet_length($4) between 1 and 262144 and btrim($4)<>''));
  return found;
end $$;

revoke all on all tables in schema aos_tasks from public, anon, authenticated, service_role;
revoke all on all functions in schema aos_tasks from public, anon, authenticated, service_role;
revoke all on function public.aos_task_submit_v1(uuid,text,timestamptz), public.aos_task_read_v1(uuid)
  from public, anon, authenticated, service_role;
grant execute on function public.aos_task_submit_v1(uuid,text,timestamptz), public.aos_task_read_v1(uuid)
  to authenticated;
commit;

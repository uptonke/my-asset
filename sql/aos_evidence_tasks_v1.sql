begin;
create table aos_close.evidence_tasks (
  id uuid primary key default gen_random_uuid(),
  owner_uid uuid not null,
  case_hash text not null check (case_hash ~ '^[0-9a-f]{64}$'),
  excerpt text not null check (length(excerpt) between 4 and 512 and excerpt ~ '^#[1-6]' and excerpt !~ '[[:cntrl:]]'),
  metric text not null check (metric in ('MANUAL','TAIEX','CBC','FOREIGN')),
  direction text check (direction in ('UP','DOWN')),
  target date,
  baseline jsonb,
  created_at timestamptz not null default statement_timestamp(),
  status text not null default 'PENDING' check (status in ('PENDING','RESOLVED','HIT','MISS','FLAT','CLOSED','MISSING')),
  checked_at timestamptz,
  actual numeric,
  receipt text,
  check (case when metric='MANUAL' then target is null and direction is null and baseline is null
    else target is not null and direction is not null and baseline is not null
      and created_at < ((target+time '09:00') at time zone 'Asia/Taipei') end),
  unique nulls not distinct (owner_uid,case_hash,excerpt,metric,target)
);
alter table aos_close.evidence_tasks enable row level security;
revoke all on aos_close.evidence_tasks from public,anon,authenticated,service_role,aos_close_writer;

create view aos_close.evidence_observations with (security_invoker=true) as
select market_day as day,r.status,r.manifest_sha256,
  case when cardinality(idx)=1 and idx[1] ~ '^加權指數收盤 [1-9][0-9]{0,8}([.][0-9]{1,6})? 點$'
    then split_part(idx[1],' ',2)::numeric end as taiex,
  case when c.figures[1] ~ '^[1-9][0-9]{0,2}[.][0-9]{3}$' then c.figures[1]::numeric end as fx,
  c.response_sha256 as fx_pin,
  case when f.figures[1] ~ '^-?[0-9]{1,18}$' then f.figures[1]::numeric end as flow,
  f.response_sha256 as flow_pin
from aos_close.reports r
cross join lateral (select array_agg(line) idx from unnest(string_to_array(r.brief,E'\n')) t(line)
  where line like '加權指數收盤 %') a
left join aos_close.context_data c on c.day=r.market_day and c.source='CBC'
  and c.stored_at<=statement_timestamp() and (c.stored_at at time zone 'Asia/Taipei')::date=c.day
  and (c.stored_at at time zone 'Asia/Taipei')::time>=time '16:00'
left join aos_close.context_data f on f.day=r.market_day and f.source='BFI82U'
  and f.stored_at<=statement_timestamp() and (f.stored_at at time zone 'Asia/Taipei')::date=f.day
  and (f.stored_at at time zone 'Asia/Taipei')::time>=time '13:30'
where r.stored_at<=statement_timestamp() and (r.stored_at at time zone 'Asia/Taipei')::date=r.market_day
  and (r.stored_at at time zone 'Asia/Taipei')::time>=time '13:30'
  and r.manifest::jsonb->>'day'=to_char(r.market_day,'YYYY-MM-DD')
  and r.manifest::jsonb->>'task'='tw-market-close' and r.manifest::jsonb->>'status'=r.status
  and r.manifest::jsonb->>'report_sha256'=encode(sha256(convert_to(r.brief,'UTF8')),'hex');
revoke all on aos_close.evidence_observations from public,anon,authenticated,service_role,aos_close_writer;

create function aos_close.evidence_owner() returns uuid language plpgsql stable set search_path='' as $$
declare uid uuid:=auth.uid();
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=uid) then raise insufficient_privilege; end if;
  return uid;
end $$;

create function aos_close.evidence_bases() returns jsonb language sql stable set search_path='' as $$
  with latest as (
    select * from aos_close.evidence_observations
    where day between (statement_timestamp() at time zone 'Asia/Taipei')::date-14 and (statement_timestamp() at time zone 'Asia/Taipei')::date
      and status='PUBLISHED' order by day desc limit 1
  )
  select jsonb_build_object(
    'TAIEX',(select jsonb_build_object('day',day,'value',taiex::text,'pin',manifest_sha256) from latest where taiex>0),
    'CBC',(select jsonb_build_object('day',day,'value',fx::text,'pin',fx_pin) from latest where fx>0),
    'FOREIGN',jsonb_build_object('value','0'))
$$;

create function public.aos_evidence_tasks_v1() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); local_now timestamp:=statement_timestamp() at time zone 'Asia/Taipei';
  first_day date:=local_now::date+(local_now::time>=time '09:00')::int;
begin
  while extract(isodow from first_day)>5 loop first_day:=first_day+1; end loop;
  return jsonb_build_object('first_day',first_day,'last_day',local_now::date+7,'bases',aos_close.evidence_bases(),'tasks',
    coalesce((select jsonb_agg((to_jsonb(t)-'owner_uid')||jsonb_build_object('actual',actual::text) order by created_at desc,id) from
      (select * from aos_close.evidence_tasks where owner_uid=uid order by created_at desc,id limit 100) t),'[]'::jsonb));
end $$;

create function public.aos_evidence_add_v1(p_case text,p_excerpt text,p_metric text,p_direction text,p_target date,p_base jsonb)
returns uuid language plpgsql security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); local_now timestamp:=clock_timestamp() at time zone 'Asia/Taipei';
  task uuid;
begin
  if p_metric <> 'MANUAL' and (p_target is null or p_target+time '09:00'<=local_now or p_target>local_now::date+7
    or extract(isodow from p_target)>5 or p_base is null or p_base='null'::jsonb
    or p_base is distinct from (aos_close.evidence_bases()->p_metric)
    or (p_base->>'day')::date>=p_target or exists(select from aos_close.reports where market_day=p_target)) then
    raise invalid_parameter_value;
  end if;
  insert into aos_close.evidence_tasks(owner_uid,case_hash,excerpt,metric,direction,target,baseline)
  values(uid,p_case,p_excerpt,p_metric,p_direction,p_target,p_base)
  on conflict do nothing returning id into task;
  if task is null then
    select id into task from aos_close.evidence_tasks where owner_uid=uid and case_hash=p_case and excerpt=p_excerpt
      and metric=p_metric and target is not distinct from p_target and direction is not distinct from p_direction
      and baseline is not distinct from p_base;
    if task is null then raise invalid_parameter_value; end if;
  end if;
  return task;
end $$;

create function public.aos_evidence_close_v1(p_id uuid) returns void language plpgsql security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner();
begin
  update aos_close.evidence_tasks set status='RESOLVED',checked_at=statement_timestamp()
    where id=p_id and owner_uid=uid and metric='MANUAL' and status='PENDING';
  if not found then raise invalid_parameter_value; end if;
end $$;

create function aos_close.check_evidence() returns void language sql set search_path='' as $$
  with due as (
    select t.id,r.status,(statement_timestamp() at time zone 'Asia/Taipei')::date>t.target as expired,
      case when r.status='PUBLISHED' then case t.metric when 'TAIEX' then r.taiex when 'CBC' then r.fx when 'FOREIGN' then r.flow end end as val,
      case t.metric when 'TAIEX' then r.manifest_sha256 when 'CBC' then r.fx_pin when 'FOREIGN' then r.flow_pin end as pin
    from aos_close.evidence_tasks t left join aos_close.evidence_observations r on r.day=t.target
    where t.status='PENDING' and t.target+time '16:30'<=statement_timestamp() at time zone 'Asia/Taipei'
  )
  update aos_close.evidence_tasks t set checked_at=statement_timestamp(),actual=d.val,receipt=d.pin,
    status=case when d.status='NO_PUBLICATION' then 'CLOSED' when d.val is null then 'MISSING'
      when d.val=(t.baseline->>'value')::numeric then 'FLAT'
      when (d.val>(t.baseline->>'value')::numeric)=(t.direction='UP') then 'HIT' else 'MISS' end
  from due d where d.id=t.id and t.status='PENDING' and (d.val is not null or d.status='NO_PUBLICATION' or d.expired)
$$;
revoke all on function aos_close.evidence_owner(),aos_close.evidence_bases(),aos_close.check_evidence(),
  public.aos_evidence_tasks_v1(),public.aos_evidence_add_v1(text,text,text,text,date,jsonb),public.aos_evidence_close_v1(uuid)
  from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_evidence_tasks_v1(),public.aos_evidence_add_v1(text,text,text,text,date,jsonb),
  public.aos_evidence_close_v1(uuid) to authenticated;
commit;

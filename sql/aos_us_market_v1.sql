begin;
create table aos_close.us_days(
  day date primary key,
  calendar jsonb not null,
  observations jsonb not null,
  stored_at timestamptz not null default statement_timestamp()
);
create table aos_close.us_tasks(
  id uuid primary key default gen_random_uuid(),
  owner_uid uuid not null,
  case_hash text not null check (case_hash ~ '^[0-9a-f]{64}$'),
  excerpt text not null check (length(excerpt) between 4 and 512 and excerpt ~ '^#[1-6]' and excerpt !~ '[[:cntrl:]]'),
  metric text not null,
  direction text not null check (direction in ('UP','DOWN')),
  horizon int not null check (horizon in (1,5,20)),
  target date not null,
  baseline jsonb not null,
  created_at timestamptz not null default statement_timestamp(),
  status text not null default 'PENDING' check (status in ('PENDING','HIT','MISS','FLAT','MISSING')),
  actual text,
  receipt text,
  checked_at timestamptz,
  unique(owner_uid,case_hash,excerpt,metric,target,horizon)
);
alter table aos_close.us_days enable row level security;
alter table aos_close.us_tasks enable row level security;
revoke all on aos_close.us_days,aos_close.us_tasks from public,anon,authenticated,service_role,aos_close_writer;

create function aos_close.us_store(d date,cal jsonb,vals jsonb) returns int
language plpgsql security definer set search_path='' as $$
declare ny timestamp:=statement_timestamp() at time zone 'America/New_York'; k text; v jsonb; n int;
begin
  if d is distinct from ny::date or ny::time<time '17:00' or jsonb_typeof(cal) is distinct from 'object'
    or jsonb_typeof(vals) is distinct from 'object' or not cal ? d::text
    or (select count(*) from jsonb_object_keys(cal))<21 then raise invalid_parameter_value; end if;
  for k,v in select * from jsonb_each(cal) loop
    if k::date::text<>k or k::date not between d and d+42 or extract(isodow from k::date)>5
      or v<>jsonb_build_array(to_char((k::date+time '09:30') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'),
        to_char((k::date+time '16:00') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'))
      and v<>jsonb_build_array(to_char((k::date+time '09:30') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'),
        to_char((k::date+time '13:00') at time zone 'America/New_York' at time zone 'UTC','HH24:MI'))
      then raise invalid_parameter_value; end if;
  end loop;
  for k,v in select * from jsonb_each(vals) loop
    if k not in ('SPX','IXIC','VIX','XLK','XLE','XLF','XLV','XLY','XLP','XLI','XLU','XLRE','XLB','XLC','DGS2','DGS10','DTWEXBGS')
      or jsonb_array_length(v)<>3 or jsonb_typeof(v->0) is distinct from 'string' or jsonb_typeof(v->1) is distinct from 'string'
      or jsonb_typeof(v->2) is distinct from 'string' or (v->>0)::date::text<>v->>0
      or (v->>0)::date not between d-14 and d or (k not in ('DGS2','DGS10','DTWEXBGS') and (v->>0)::date<>d)
      or v->>1 !~ '^[0-9]{1,8}([.][0-9]{1,6})?$' or (v->>1)::numeric<=0 or v->>2 !~ '^[0-9a-f]{64}$'
      then raise invalid_parameter_value; end if;
  end loop;
  insert into aos_close.us_days as old(day,calendar,observations) values(d,cal,vals)
    on conflict(day) do update set observations=excluded.observations||old.observations
    where old.calendar=excluded.calendar;
  if not found then raise invalid_parameter_value; end if;
  select count(*) into n from aos_close.us_days u cross join lateral jsonb_object_keys(u.observations) where u.day=d;
  return n;
end $$;

create function aos_close.us_latest() returns aos_close.us_days language sql stable set search_path='' as $$
  select * from aos_close.us_days where day>=(statement_timestamp() at time zone 'America/New_York')::date-7
    and (stored_at at time zone 'America/New_York')::date=day and stored_at<=statement_timestamp()
    and (stored_at at time zone 'America/New_York')::time>=time '17:00'
    order by day desc limit 1
$$;

create function public.aos_us_snapshot_v1() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare s aos_close.us_days;
begin
  perform aos_close.evidence_owner();
  s:=aos_close.us_latest();
  if s.day is null or not s.observations ?& array['SPX','IXIC'] then return null; end if;
  return (select jsonb_build_object('day',s.day,
    'quotes',jsonb_object_agg(k,v->>1) filter(where not factor),
    'macro',coalesce(jsonb_object_agg(k,jsonb_build_array(v->>0,v->>1)) filter(where factor),'{}'::jsonb))
    from jsonb_each(s.observations) e(k,v) cross join lateral (select k in ('DGS2','DGS10','DTWEXBGS') factor) a);
end $$;

create function aos_close.us_terms() returns jsonb language plpgsql stable set search_path='' as $$
declare s aos_close.us_days:=aos_close.us_latest(); dates date[];
begin
  select array_agg(k::date order by k) into dates from jsonb_object_keys(s.calendar) k where k::date>s.day;
  if dates[20] is null or statement_timestamp()>=((dates[1]+time '09:30') at time zone 'America/New_York') then
    return '{"bases":{},"horizons":{}}'::jsonb;
  end if;
  return jsonb_build_object('horizons',jsonb_build_object('1',dates[1],'5',dates[5],'20',dates[20]),
    'bases',coalesce((select jsonb_object_agg(k,jsonb_build_object('day',s.day,'value',v->>1,'pin',v->>2))
      from jsonb_each(s.observations) e(k,v) where k not in ('DGS2','DGS10','DTWEXBGS')),'{}'::jsonb));
end $$;

create function public.aos_evidence_tasks_v2() returns jsonb language plpgsql stable security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); tw jsonb:=public.aos_evidence_tasks_v1(); us jsonb:=aos_close.us_terms();
begin
  return tw||jsonb_build_object('bases',(tw->'bases')||(us->'bases'),'horizons',us->'horizons',
    'tasks',coalesce((select jsonb_agg(item order by (item->>'created_at')::timestamptz desc) from (
      select value as item,(value->>'created_at')::timestamptz as stamp from jsonb_array_elements(tw->'tasks')
      union all select to_jsonb(t)-'owner_uid',created_at from aos_close.us_tasks t where owner_uid=uid
      order by stamp desc limit 100
    ) x),'[]'::jsonb));
end $$;

create function public.aos_us_register_v1(p_case text,p_excerpt text,p_metric text,p_direction text,p_horizon int,p_target date,p_base jsonb)
returns uuid language plpgsql security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); terms jsonb:=aos_close.us_terms(); task uuid;
begin
  if p_base is null or p_target is null or p_base is distinct from terms->'bases'->p_metric
    or p_target is distinct from (terms->'horizons'->>p_horizon::text)::date
    or clock_timestamp()>=(((terms#>>'{horizons,1}')::date+time '09:30') at time zone 'America/New_York')
    then raise invalid_parameter_value; end if;
  insert into aos_close.us_tasks(owner_uid,case_hash,excerpt,metric,direction,horizon,target,baseline)
    values(uid,p_case,p_excerpt,p_metric,p_direction,p_horizon,p_target,p_base)
    on conflict do nothing returning id into task;
  if task is null then
    select id into task from aos_close.us_tasks where owner_uid=uid and case_hash=p_case and excerpt=p_excerpt
      and metric=p_metric and direction=p_direction and horizon=p_horizon and target=p_target and baseline=p_base;
    if task is null then raise invalid_parameter_value; end if;
  end if;
  return task;
end $$;

create function aos_close.us_settle() returns void language sql set search_path='' as $$
  with due as (
    select t.id,d.observations->t.metric->>1 val,d.observations->t.metric->>2 pin,
      (statement_timestamp() at time zone 'America/New_York')::date>t.target expired
    from aos_close.us_tasks t left join aos_close.us_days d on d.day=t.target and d.stored_at<=statement_timestamp()
      and (d.stored_at at time zone 'America/New_York')::date=d.day
      and (d.stored_at at time zone 'America/New_York')::time>=time '17:00'
    where t.status='PENDING' and statement_timestamp()>=((t.target+time '17:00') at time zone 'America/New_York')
  )
  update aos_close.us_tasks t set actual=d.val,receipt=d.pin,checked_at=statement_timestamp(),
    status=case when d.val is null then 'MISSING' when d.val::numeric=(t.baseline->>'value')::numeric then 'FLAT'
      when (d.val::numeric>(t.baseline->>'value')::numeric)=(t.direction='UP') then 'HIT' else 'MISS' end
  from due d where t.id=d.id and t.status='PENDING' and (d.val is not null or d.expired)
$$;
revoke all on function aos_close.us_store(date,jsonb,jsonb),aos_close.us_latest(),aos_close.us_terms(),aos_close.us_settle(),
  public.aos_us_snapshot_v1(),public.aos_evidence_tasks_v2(),public.aos_us_register_v1(text,text,text,text,int,date,jsonb)
  from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function aos_close.us_store(date,jsonb,jsonb) to aos_close_writer;
grant execute on function public.aos_us_snapshot_v1(),public.aos_evidence_tasks_v2(),
  public.aos_us_register_v1(text,text,text,text,int,date,jsonb) to authenticated;
commit;

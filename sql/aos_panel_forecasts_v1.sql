begin;
alter table aos_close.us_tasks
  add column benchmark jsonb,
  add column benchmark_actual text,
  add column benchmark_receipt text,
  add column spread_pp numeric;
create unique index us_panel_forecast_identity on aos_close.us_tasks(owner_uid,case_hash,metric,horizon)
  where benchmark is not null;

create function public.aos_us_snapshot_v2() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare snap jsonb:=public.aos_us_snapshot_v1(); s aos_close.us_days:=aos_close.us_latest();
begin
  if snap is null then return null; end if;
  return snap||jsonb_build_object('close_utc',s.calendar->s.day::text->>1,
    'horizons',aos_close.us_terms()->'horizons');
end $$;
revoke all on function public.aos_us_snapshot_v2() from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_us_snapshot_v2() to authenticated;

create function public.aos_panel_forecasts_v1(p_owner uuid,p_case text,p_day date,p_dates jsonb,p_spx text,p_plans jsonb)
returns integer language plpgsql security definer set search_path='' as $$
declare terms jsonb:=aos_close.us_terms(); b jsonb:=terms#>'{bases,SPX}'; plan jsonb; base jsonb;
  h integer; sector text; note text; target_day date;
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=p_owner)
    then raise insufficient_privilege; end if;
  if b is null or b->>'value' is distinct from p_spx or (b->>'day')::date is distinct from p_day
    or terms->'horizons' is distinct from p_dates or jsonb_typeof(p_plans) is distinct from 'array'
    or jsonb_array_length(p_plans) not between 1 and 3
    or (select count(distinct v->>'sector') from jsonb_array_elements(p_plans) v)<>jsonb_array_length(p_plans)
    then raise invalid_parameter_value; end if;
  for plan in select value from jsonb_array_elements(p_plans) loop
    sector:=plan->>'sector';
    base:=terms->'bases'->sector;
    if sector not in ('XLK','XLE','XLF','XLV','XLY','XLP','XLI','XLU','XLRE','XLB','XLC')
      or base is null or base->>'value' is distinct from plan->>'price'
      or coalesce(plan->>'news','') !~ '^N([1-9]|1[0-9]|2[0-3])$'
      or coalesce(length(plan->>'title'),0) not between 1 and 180
      or coalesce(plan->>'direction','') not in ('UP','DOWN') then raise invalid_parameter_value; end if;
    note:='#4 CIO · '||(plan->>'news')||' · '||(plan->>'title');
    foreach h in array array[1,5,20] loop
      target_day:=(p_dates->>h::text)::date;
      insert into aos_close.us_tasks(owner_uid,case_hash,excerpt,metric,direction,horizon,target,baseline,benchmark)
        values(p_owner,p_case,note,sector,plan->>'direction',h,target_day,base,b)
        on conflict do nothing;
      if not found and not exists(select from aos_close.us_tasks t where t.owner_uid=p_owner and t.case_hash=p_case
        and t.metric=sector and t.horizon=h and t.target=target_day and t.direction=plan->>'direction'
        and t.baseline=base and t.benchmark=b and t.excerpt=note) then raise invalid_parameter_value; end if;
    end loop;
  end loop;
  if clock_timestamp()>=(((p_dates->>'1')::date+time '09:30') at time zone 'America/New_York')
    or (select count(*) from aos_close.us_tasks where owner_uid=p_owner and case_hash=p_case and benchmark is not null)
      <>3*jsonb_array_length(p_plans) then raise invalid_parameter_value; end if;
  return 3*jsonb_array_length(p_plans);
end $$;
revoke all on function public.aos_panel_forecasts_v1(uuid,text,date,jsonb,text,jsonb) from public,anon,authenticated,aos_close_writer;
grant execute on function public.aos_panel_forecasts_v1(uuid,text,date,jsonb,text,jsonb) to service_role;

create or replace function aos_close.us_settle() returns void language sql set search_path='' as $$
  with due as (
    select t.id,d.observations->t.metric->>1 val,d.observations->t.metric->>2 pin,
      case when t.benchmark is not null then d.observations#>>'{SPX,1}' end idx,
      case when t.benchmark is not null then d.observations#>>'{SPX,2}' end idx_pin,
      (t.baseline->>'value')::numeric base,(t.benchmark->>'value')::numeric ref,
      (statement_timestamp() at time zone 'America/New_York')::date>t.target expired
    from aos_close.us_tasks t left join aos_close.us_days d on d.day=t.target and d.stored_at<=statement_timestamp()
      and (d.stored_at at time zone 'America/New_York')::date=d.day
      and (d.stored_at at time zone 'America/New_York')::time>=time '17:00'
    where t.status='PENDING' and statement_timestamp()>=((t.target+time '17:00') at time zone 'America/New_York')
  ), scored as (
    select *,case when ref is null then val::numeric-base else val::numeric*ref-idx::numeric*base end delta from due
  )
  update aos_close.us_tasks t set actual=d.val,receipt=d.pin,benchmark_actual=d.idx,benchmark_receipt=d.idx_pin,
    spread_pp=round(100*d.delta/(d.base*d.ref),8),checked_at=statement_timestamp(),
    status=case when d.delta is null then 'MISSING' when d.delta=0 then 'FLAT'
      when (d.delta>0)=(t.direction='UP') then 'HIT' else 'MISS' end
  from scored d where t.id=d.id and t.status='PENDING' and (d.delta is not null or d.expired)
$$;
commit;

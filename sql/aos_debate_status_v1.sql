begin;
alter table aos_close.debate_runs
  add column seen_at timestamptz,
  add column step integer check(step between 1 and 6),
  add column updated_at timestamptz,
  add column stage text,
  add column reason text;

create function public.aos_debate_progress_v1(p_owner uuid,p_id bigint,p_step integer,
  p_stage text default null,p_reason text default null,p_charge integer default null)
returns boolean language plpgsql security definer set search_path='' as $$
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=p_owner) then raise insufficient_privilege; end if;
  if p_step is null or p_step not between 1 and 6 or
    (p_charge is null)<>(p_stage is null) or (p_charge is null)<>(p_reason is null)
    or (p_stage not in ('BUILD','NETWORK','TURN','RESPONSE','DEADLINE','STOPPED','PROGRESS') and p_stage !~ '^HTTP_[1-5][0-9]{2}$')
    or p_reason not in ('UNVERIFIED','ENVELOPE','BLOCKED','BODY_JSON','BODY_LIMIT','BODY_READ','BODY_TIMEOUT',
      'CACHE','CANDIDATES','FINISH','INPUT_LIMIT','MAX_TOKENS','MODEL','OUTPUT_LIMIT','PARTS','REFUSAL','USAGE',
      'CHALLENGE','CITATION','DUPLICATE_REPLY','FORECAST','FORMAT','FUTURE','QUESTION','REFS','REPEAT','REPLY','REVIEWS')
    then raise invalid_parameter_value; end if;
  update aos_close.debate_runs set step=p_step,updated_at=clock_timestamp(),stage=p_stage,reason=p_reason,charge=p_charge
    where id=p_id and owner_uid=p_owner and kind='AUTO' and charge is null
      and ((p_charge is null and coalesce(step,0)+1=p_step)
        or (p_charge is not null and (step=p_step or (p_stage='PROGRESS' and coalesce(step,0)+1=p_step))));
  return found;
end $$;
revoke all on function public.aos_debate_progress_v1(uuid,bigint,integer,text,text,integer)
  from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_debate_progress_v1(uuid,bigint,integer,text,text,integer) to service_role;

create function aos_close.debate_status(d date,remaining_day bigint,remaining_month bigint)
returns jsonb language plpgsql stable set search_path='' as $$
declare active boolean:=false; minimum constant integer:=144384;
  s aos_close.us_days:=aos_close.us_latest(); missing text[]:='{}'; status text; why text;
  local_time time:=(statement_timestamp() at time zone 'Asia/Taipei')::time;
  closed boolean:=extract(isodow from d)>5 or (s.day<d and not s.calendar ? d::text
    and exists(select from jsonb_object_keys(s.calendar) k where k::date>d));
  run aos_close.debate_runs;
begin
  if to_regclass('cron.job') is not null then
    select exists(select from cron.job j where j.jobname='aos-debate-daily-v1' and j.active) into active;
  end if;
  select * into run from aos_close.debate_runs where owner_uid=aos_close.evidence_owner() and day=d and kind='AUTO';
  if not exists(select from public.aos_morning_brief_v1 where brief_date=d and completed_at<=statement_timestamp()
    and item_count between 1 and 23 and jsonb_array_length(news_items)=item_count) then
    missing:=array_append(missing,'MUSE_V2');
  end if;
  if s.day is null or not exists(select from jsonb_object_keys(s.observations) k where k like 'XL%')
    or (not closed and (aos_close.us_terms()#>>'{horizons,1}') is distinct from d::text) then
    missing:=array_append(missing,'US_CLOSE');
  end if;
  if run.id is not null then
    status:=case when run.archive is not null then 'DONE' when run.charge is not null then 'FAILED'
      when statement_timestamp()-run.started>interval '4 minutes' then 'UNCONFIRMED' else 'RUNNING' end;
    why:=case when status='UNCONFIRMED' then 'NO_RECEIPT' else run.reason end;
  elsif not active then status:='DISABLED'; why:='CRON_INACTIVE';
  elsif closed then status:='CLOSED'; why:=case when extract(isodow from d)>5 then 'WEEKEND' else 'US_HOLIDAY' end;
  elsif remaining_month<minimum or remaining_day<minimum then
    status:='BUDGET_EXHAUSTED'; why:=case when remaining_month<minimum then 'MONTH' else 'DAY' end;
  elsif exists(select from aos_close.debate_dispatch where day=d) then
    status:='UNCONFIRMED'; why:='DISPATCHED';
  elsif local_time>=time '12:00' then status:='MISSED'; why:='WINDOW_ENDED';
  elsif cardinality(missing)>0 then status:='WAITING_DATA'; why:=missing[1];
  elsif local_time<time '08:35' then status:='WAITING'; why:='BEFORE_WINDOW';
  else status:='READY'; end if;
  return jsonb_build_object('auto_status',status,'auto_reason',why,'cron_active',active,
    'min_auto_reserve_usd_micros',minimum,'missing_inputs',missing);
end $$;
revoke all on function aos_close.debate_status(date,bigint,bigint) from public,anon,authenticated,service_role,aos_close_writer;

drop function public.aos_debate_history_v1(bigint,bigint);
create function public.aos_debate_history_v1(p_before bigint default null,p_id bigint default null,p_seen_id bigint default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date;
  used bigint; monthly bigint; runs jsonb;
begin
  if p_seen_id is not null then
    if p_seen_id<=0 or p_id is not null then raise invalid_parameter_value; end if;
    update aos_close.debate_runs set seen_at=clock_timestamp()
      where owner_uid=uid and id=p_seen_id and archive is not null and seen_at is null;
  end if;
  if p_id is not null then return (select archive from aos_close.debate_runs where owner_uid=uid and id=p_id); end if;
  select coalesce(sum(coalesce(charge,reserved)) filter(where day=d),0),coalesce(sum(coalesce(charge,reserved)),0)
    into used,monthly from aos_close.debate_runs where owner_uid=uid and day between date_trunc('month',d::timestamp)::date and d;
  select coalesce(jsonb_agg(r order by r.seq desc),'[]') into runs from (
    select id seq,started,kind,source,coalesce(charge,reserved) amount,seen_at,updated_at,
      case when archive is not null then 'DONE' when charge is not null then 'INTERRUPTED' else 'RESERVED' end state,
      case when charge is null and started>=statement_timestamp()-interval '4 minutes' then step end current_step,
      case when charge is null and started>=statement_timestamp()-interval '4 minutes' then (array['CIO','CRO','AUDITOR'])[1+(step-1)%3] end current_role,
      case when charge is null and started>=statement_timestamp()-interval '4 minutes' then (array['gemini-helium','gpt-6-luna','claude-haiku-5-5'])[1+(step-1)%3] end current_model,
      case when stage is not null then step end step,stage,reason
    from aos_close.debate_runs where owner_uid=uid and (p_before is null or id<p_before) order by id desc limit 20
  ) r;
  return jsonb_build_object('day',d,'daily',200000,'monthly',5000000,'used',used,'month_used',monthly,'runs',runs)
    || aos_close.debate_status(d,200000-used,5000000-monthly);
end $$;
revoke all on function public.aos_debate_history_v1(bigint,bigint,bigint) from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_debate_history_v1(bigint,bigint,bigint) to authenticated;
commit;

begin;
create table aos_close.debate_runs(
  id bigint generated always as identity primary key,
  owner_uid uuid not null,
  day date not null,
  started timestamptz not null default clock_timestamp(),
  kind text not null check(kind in ('AUTO','PANEL','GEMINI')),
  source text not null check(source in ('SAMPLE','MORNING','CLOSE','EVENT','US','CROSS')),
  reserved integer not null check(reserved between 1 and 200000),
  charge integer check(charge between 0 and reserved),
  archive jsonb,
  check(archive is null or charge is not null)
);
create unique index debate_auto_day on aos_close.debate_runs(owner_uid,day) where kind='AUTO';
create index debate_month on aos_close.debate_runs(owner_uid,day);
create table aos_close.debate_dispatch(
  day date primary key,
  ticket uuid not null unique default gen_random_uuid(),
  expires timestamptz not null default clock_timestamp()+interval '3 minutes'
);
alter table aos_close.debate_runs enable row level security;
alter table aos_close.debate_dispatch enable row level security;
revoke all on aos_close.debate_runs,aos_close.debate_dispatch from public,anon,authenticated,service_role,aos_close_writer;

create function aos_close.debate_inputs() returns jsonb language plpgsql stable set search_path='' as $$
declare d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date;
  s aos_close.us_days:=aos_close.us_latest(); dates jsonb:=aos_close.us_terms()->'horizons';
  morning jsonb; snapshot jsonb;
begin
  if dates->>'1' is distinct from d::text or s.day is null or not s.observations ?& array['SPX','IXIC']
    or not exists(select from jsonb_object_keys(s.observations) k where k like 'XL%') then return null; end if;
  select jsonb_build_object('version','AOS_MACRO_BRIEF_V2','date',brief_date,
    'at',floor(extract(epoch from completed_at)*1000)::bigint,'count',item_count,
    'headline',headline,'limited',limited,'items',news_items) into morning
    from public.aos_morning_brief_v1 where brief_date=d and completed_at<=statement_timestamp()
      and item_count between 1 and 23 and jsonb_array_length(news_items)=item_count;
  if morning is null then return null; end if;
  select jsonb_build_object('day',s.day,'close_utc',s.calendar->s.day::text->>1,'horizons',dates,
    'quotes',jsonb_object_agg(k,v->>1) filter(where not factor),
    'macro',coalesce(jsonb_object_agg(k,jsonb_build_array(v->>0,v->>1)) filter(where factor),'{}'::jsonb))
    into snapshot from jsonb_each(s.observations) e(k,v) cross join lateral (select k in ('DGS2','DGS10','DTWEXBGS') factor) a;
  return jsonb_build_object('morning',morning,'american',snapshot);
end $$;

create function public.aos_debate_inputs_v1(p_owner uuid,p_ticket uuid) returns jsonb
language plpgsql security definer set search_path='' as $$
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=p_owner) then raise insufficient_privilege; end if;
  if exists(select from aos_close.debate_dispatch where ticket=p_ticket and expires>clock_timestamp()
    and day=(statement_timestamp() at time zone 'Asia/Taipei')::date) then return aos_close.debate_inputs(); end if;
  return null;
end $$;

create function public.aos_debate_reserve_v1(p_owner uuid,p_day date,p_kind text,p_source text,p_amount integer,p_ticket uuid)
returns text language plpgsql security definer set search_path='' as $$
declare used_day bigint; used_month bigint; new_id bigint;
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=p_owner) then raise insufficient_privilege; end if;
  perform pg_advisory_xact_lock(80790001);
  if p_day is distinct from (clock_timestamp() at time zone 'Asia/Taipei')::date then return 'STALE'; end if;
  if p_kind='AUTO' then
    if p_source<>'US' or public.aos_debate_inputs_v1(p_owner,p_ticket) is null then return 'STALE'; end if;
    delete from aos_close.debate_dispatch where ticket=p_ticket;
    if not found then return 'STALE'; end if;
  elsif p_ticket is not null then raise invalid_parameter_value; end if;
  select coalesce(sum(coalesce(charge,reserved)) filter(where day=p_day),0),coalesce(sum(coalesce(charge,reserved)),0)
    into used_day,used_month from aos_close.debate_runs where owner_uid=p_owner and day between date_trunc('month',p_day::timestamp)::date and p_day;
  if used_month+p_amount>5000000 then return 'MONTH'; end if;
  if used_day+p_amount>200000 then return 'DAY'; end if;
  insert into aos_close.debate_runs(owner_uid,day,kind,source,reserved)
    values(p_owner,p_day,p_kind,p_source,p_amount) on conflict do nothing returning id into new_id;
  return coalesce(new_id::text,'DUPLICATE');
end $$;

create function public.aos_debate_finish_v1(p_owner uuid,p_id bigint,p_charge integer,p_archive jsonb)
returns boolean language plpgsql security definer set search_path='' as $$
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=p_owner) then raise insufficient_privilege; end if;
  if p_charge is null or (p_archive is not null and (jsonb_typeof(p_archive)<>'object'
    or not p_archive ?& array['preview','result'] or octet_length(p_archive::text)>196608)) then raise invalid_parameter_value; end if;
  update aos_close.debate_runs set charge=p_charge,archive=p_archive where id=p_id and owner_uid=p_owner and charge is null;
  return found;
end $$;

create function public.aos_debate_history_v1(p_before bigint default null,p_id bigint default null)
returns jsonb language plpgsql security definer stable set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date;
begin
  if p_id is not null then return (select archive from aos_close.debate_runs where owner_uid=uid and id=p_id); end if;
  return jsonb_build_object('day',d,'daily',200000,'monthly',5000000,
    'used',(select coalesce(sum(coalesce(charge,reserved)),0) from aos_close.debate_runs where owner_uid=uid and day=d),
    'month_used',(select coalesce(sum(coalesce(charge,reserved)),0) from aos_close.debate_runs
      where owner_uid=uid and day between date_trunc('month',d::timestamp)::date and d),
    'runs',coalesce((select jsonb_agg(r order by r.seq desc) from (
      select id seq,started,kind,source,coalesce(charge,reserved) amount,case when archive is not null then 'DONE'
        when charge is not null then 'INTERRUPTED' else 'RESERVED' end state
      from aos_close.debate_runs where owner_uid=uid and (p_before is null or id<p_before) order by id desc limit 20
    ) r),'[]'));
end $$;
revoke all on function aos_close.debate_inputs(),public.aos_debate_inputs_v1(uuid,uuid),
  public.aos_debate_reserve_v1(uuid,date,text,text,integer,uuid),public.aos_debate_finish_v1(uuid,bigint,integer,jsonb),
  public.aos_debate_history_v1(bigint,bigint) from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_debate_inputs_v1(uuid,uuid),public.aos_debate_reserve_v1(uuid,date,text,text,integer,uuid),
  public.aos_debate_finish_v1(uuid,bigint,integer,jsonb) to service_role;
grant execute on function public.aos_debate_history_v1(bigint,bigint) to authenticated;
commit;

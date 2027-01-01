begin;
alter table aos_close.us_days add column recovered jsonb not null default '{}',
  add column recovered_at timestamptz;

create function aos_close.us_complete_days() returns setof date
language sql stable security definer set search_path='' as $$
  select day from aos_close.us_days
    where day between (statement_timestamp() at time zone 'America/New_York')::date-7
      and (statement_timestamp() at time zone 'America/New_York')::date
      and (select count(*) from jsonb_object_keys(observations || recovered))=17
$$;
revoke all on function aos_close.us_complete_days() from public,anon,authenticated,service_role;
grant execute on function aos_close.us_complete_days() to aos_close_writer;

create or replace function aos_close.us_store(d date,cal jsonb,vals jsonb) returns int
language plpgsql security definer set search_path='' as $$
declare ny timestamp:=statement_timestamp() at time zone 'America/New_York'; k text; v jsonb; n int;
begin
  if d is null or d not between ny::date-7 and ny::date or (d=ny::date and ny::time<time '17:00') or jsonb_typeof(cal) is distinct from 'object'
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
  if d=ny::date then
    insert into aos_close.us_days as old(day,calendar,observations) values(d,cal,vals)
      on conflict(day) do update set observations=excluded.observations||old.observations
      where old.calendar=excluded.calendar;
  else
    insert into aos_close.us_days as old(day,calendar,observations,recovered,recovered_at)
      values(d,cal,'{}',vals,statement_timestamp())
      on conflict(day) do update set
        recovered=(excluded.recovered - array(select jsonb_object_keys(old.observations))) || old.recovered,
        recovered_at=case when (old.observations || old.recovered) ?& array(select jsonb_object_keys(excluded.recovered))
          then old.recovered_at else statement_timestamp() end
      where old.calendar=excluded.calendar;
  end if;
  if not found then raise invalid_parameter_value; end if;
  select count(*) into n from aos_close.us_days u cross join lateral jsonb_object_keys(u.observations || u.recovered) where u.day=d;
  return n;
end $$;

create or replace function aos_close.us_latest() returns aos_close.us_days language plpgsql stable set search_path='' as $$
declare s aos_close.us_days;
begin
  select * into s from aos_close.us_days
    where day between (statement_timestamp() at time zone 'America/New_York')::date-7
      and (statement_timestamp() at time zone 'America/New_York')::date
      and stored_at<=statement_timestamp()
      and ((stored_at at time zone 'America/New_York')::date=day
        and (stored_at at time zone 'America/New_York')::time>=time '17:00'
        or (stored_at at time zone 'America/New_York')::date>day and observations='{}')
      and (recovered='{}' or (recovered_at at time zone 'America/New_York')::date>day and recovered_at<=statement_timestamp())
      and (observations || recovered) ?& array['SPX','IXIC']
    order by day desc limit 1;
  s.observations:=s.recovered || s.observations;
  return s;
end $$;
commit;

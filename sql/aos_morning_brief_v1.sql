begin;
create role muse_gateway nologin noinherit;
create schema morning_private;
revoke all on schema morning_private from public, anon, authenticated, service_role;
create table public.aos_morning_brief_v1 (
  brief_date date primary key,
  completed_at timestamptz not null,
  item_count integer not null check (item_count >= 0),
  headline text,
  limited boolean not null,
  check (brief_date = (completed_at at time zone 'Asia/Taipei')::date),
  check ((item_count = 0 and headline is null) or
         (item_count > 0 and headline is not null and length(btrim(headline)) between 1 and 180
          and headline !~ '[[:cntrl:]<>]'))
);
create table morning_private.attempts (
  request_id uuid primary key,
  attempted_at timestamptz not null default clock_timestamp(),
  operation text not null,
  outcome text not null
);
alter table public.aos_morning_brief_v1 enable row level security;
alter table morning_private.attempts enable row level security;
revoke all on public.aos_morning_brief_v1, morning_private.attempts
  from public, anon, authenticated, service_role, muse_gateway;

create function morning_private.deliver(op text, payload jsonb, request_id uuid)
returns text language plpgsql security definer set search_path='' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  fields text[] := array['version','date','at','count','headline','limited'];
  stamp timestamptz;
  outcome text;
begin
  begin
    if op = 'check' and payload is null then
      outcome := case when exists(select from public.aos_morning_brief_v1 where brief_date=today)
        then 'PRESENT' else 'MISSING' end;
    elsif op in ('publish','repair') and jsonb_typeof(payload)='object'
      and payload ?& fields and payload - fields = '{}'::jsonb
      and payload->>'version'='AOS_MACRO_BRIEF_V1'
      and payload->>'date'=to_char(today,'YYYY-MM-DD')
      and jsonb_typeof(payload->'at')='number' and (payload->>'at') ~ '^[0-9]{13}$'
      and jsonb_typeof(payload->'count')='number' and (payload->>'count') ~ '^[0-9]{1,9}$'
      and jsonb_typeof(payload->'headline') in ('null','string')
      and jsonb_typeof(payload->'limited')='boolean' then
      stamp := to_timestamp((payload->>'at')::bigint / 1000.0);
      if stamp > statement_timestamp() or (stamp at time zone 'Asia/Taipei')::date <> today then
        outcome := 'INVALID';
      else
        insert into public.aos_morning_brief_v1 as prior
          (brief_date, completed_at, item_count, headline, limited)
        values (today, stamp, (payload->>'count')::integer, payload->>'headline', (payload->>'limited')::boolean)
        on conflict (brief_date) do update set
          (completed_at,item_count,headline,limited) =
          (excluded.completed_at,excluded.item_count,excluded.headline,excluded.limited)
        where op='publish' and excluded.completed_at >= prior.completed_at;
        outcome := case when found then 'STORED' when op='repair' then 'PRESENT' else 'STALE' end;
      end if;
    else
      outcome := 'INVALID';
    end if;
  exception when check_violation or data_exception then outcome := 'INVALID';
    when others then outcome := 'FAILED';
  end;
  insert into morning_private.attempts(request_id,operation,outcome)
    values (request_id,case when op in ('publish','repair','check') then op else 'invalid' end,outcome);
  return outcome;
end $$;
revoke all on function morning_private.deliver(text,jsonb,uuid) from public, anon, authenticated, service_role;
grant usage on schema morning_private to muse_gateway;
grant execute on function morning_private.deliver(text,jsonb,uuid) to muse_gateway;

create function public.morning_status_v1()
returns jsonb language plpgsql stable security definer set search_path='' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  item public.aos_morning_brief_v1;
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=auth.uid()) then
    raise insufficient_privilege;
  end if;
  select * into item from public.aos_morning_brief_v1
    where brief_date<=today and completed_at<=statement_timestamp() order by brief_date desc limit 1;
  if not found then return null; end if;
  if item.brief_date < today then return jsonb_build_object('expired',item.brief_date); end if;
  return jsonb_build_object('version','AOS_MACRO_BRIEF_V1','date',item.brief_date,
    'at',floor(extract(epoch from item.completed_at)*1000)::bigint,'count',item.item_count,
    'headline',item.headline,'limited',item.limited);
end $$;
revoke all on function public.morning_status_v1() from public, anon, authenticated, service_role, muse_gateway;
grant execute on function public.morning_status_v1() to authenticated;
commit;

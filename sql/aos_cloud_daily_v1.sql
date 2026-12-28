begin;
create schema aos_daily;
revoke all on schema aos_daily from public, anon, authenticated, service_role;

create table aos_daily.consent (
  singleton boolean primary key default true check (singleton),
  owner_uid uuid not null,
  key_hash bytea not null check (octet_length(key_hash)=32),
  generation uuid not null default gen_random_uuid(),
  rules jsonb
);
create table aos_daily.scopes (
  agent text check (agent in ('CIO','CRO','AUDITOR')),
  field text check (field in ('positions','transactions')),
  primary key(agent,field)
);
create table aos_daily.runs (
  owner_uid uuid not null,
  day date not null,
  slot int not null check(slot in (1,2)),
  generation uuid not null,
  ticket uuid not null default gen_random_uuid(),
  started timestamp not null,
  status text not null default 'RUNNING',
  ledger_read boolean not null default false,
  report text,
  primary key(owner_uid,day,slot)
);
alter table aos_daily.consent enable row level security;
alter table aos_daily.scopes enable row level security;
alter table aos_daily.runs enable row level security;
revoke all on all tables in schema aos_daily from public, anon, authenticated, service_role;

create function aos_daily.rotate() returns trigger language plpgsql set search_path='' as $$
begin
  if tg_table_name='consent' then
    new.generation := gen_random_uuid();
    return new;
  end if;
  update aos_daily.consent set generation=gen_random_uuid();
  return null;
end $$;
create trigger consent_change before insert or update on aos_daily.consent
for each row execute function aos_daily.rotate();
create trigger scopes_change after insert or update or delete or truncate on aos_daily.scopes
for each statement execute function aos_daily.rotate();

create function aos_daily.local_time() returns timestamp language sql stable set search_path='' as $$
  select statement_timestamp() at time zone 'Asia/Taipei'
$$;
revoke all on all functions in schema aos_daily from public, anon, authenticated, service_role;

create function public.aos_daily_worker_v1(action text, day date, ticket uuid default null,
  target date default null, outcome text default null, body text default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  stamp timestamp := aos_daily.local_time();
  attempt int := case when stamp::time >= time '18:35' then 2 else 1 end;
  secret text := current_setting('request.headers',true)::jsonb->>'x-aos-daily-key';
  policy aos_daily.consent;
  prior aos_daily.runs;
  news public.aos_morning_brief_v1;
begin
  if day is distinct from stamp::date or stamp::time < time '17:05'
     or secret is null or secret !~ '^[0-9a-f]{64}$' then raise insufficient_privilege; end if;
  select c.* into policy from aos_daily.consent c join public.price_reader_owner_v105 p
    on p.id=1 and p.owner_uid=c.owner_uid
    where c.key_hash=sha256(convert_to(secret,'UTF8')) for update of c;
  if not found or (select count(*) from aos_daily.scopes)<>6 then raise insufficient_privilege; end if;
  select r.* into prior from aos_daily.runs r where r.owner_uid=policy.owner_uid
    and r.day=$2 order by r.slot desc limit 1;
  if prior.status='RUNNING' and (prior.generation<>policy.generation or
      stamp >= prior.started + interval '15 minutes') then
    update aos_daily.runs r set status='INTERRUPTED' where r.owner_uid=policy.owner_uid
      and r.day=$2 and r.slot=prior.slot;
    prior.status := 'INTERRUPTED';
  end if;
  if action='claim' then
    if prior.slot is not null and not (prior.status='RETRY' and prior.slot<attempt
        and prior.generation=policy.generation) then
      return jsonb_build_object('status',prior.status);
    end if;
    insert into aos_daily.runs(owner_uid,day,slot,generation,started)
      values(policy.owner_uid,$2,attempt,policy.generation,stamp) returning * into prior;
    return jsonb_build_object('status','RUNNING','slot',attempt,'ticket',prior.ticket,'rules',policy.rules);
  end if;
  if prior.status is distinct from 'RUNNING' or prior.ticket is distinct from ticket then
    raise insufficient_privilege;
  end if;
  if action='batch' then
    return coalesce((select jsonb_build_object('day',market_day,'pin',manifest_sha256,
        'digest',archive_sha256,'archive',encode(replay_zip,'hex'))
      from aos_close.reports where market_day=target and target between day-14 and day
        and stored_at<=statement_timestamp() and status='PUBLISHED'),'null'::jsonb);
  elsif action='morning' then
    select * into news from public.aos_morning_brief_v1 where brief_date<=day
      and completed_at<=statement_timestamp() order by brief_date desc limit 1;
    if not found then return 'null'::jsonb; end if;
    if news.brief_date<day then return jsonb_build_object('expired',news.brief_date); end if;
    return jsonb_build_object('version','AOS_MACRO_BRIEF_V1','date',news.brief_date,
      'at',floor(extract(epoch from news.completed_at)*1000)::bigint,'count',news.item_count,
      'headline',news.headline,'limited',news.limited);
  elsif action='ledger' and not prior.ledger_read then
    update aos_daily.runs r set ledger_read=true where r.owner_uid=policy.owner_uid
      and r.day=$2 and r.slot=prior.slot;
    return (select jsonb_build_array(jsonb_build_object('id',p.id,
      'history_data',(select jsonb_agg(jsonb_build_object('date',h->'date','assets',h->'assets',
        'valuation',case when h->>'date'=latest then h->'valuation' end) order by n)
        from (select h,n,max(h->>'date') over () as latest
          from jsonb_array_elements(p.history_data::jsonb) with ordinality as items(h,n)) history),
      'ledger_data',(select jsonb_agg((select jsonb_object_agg(k,v) from jsonb_each(item) as fields(k,v)
        where k in ('date','type','ticker','shares','category','totalCashFlow','subscription')) order by n)
        from jsonb_array_elements(p.ledger_data::jsonb) with ordinality as items(item,n))))
      from public.portfolio_db p where p.id=1);
  elsif action='finish' then
    if (outcome in ('DELIVERED','PARTIAL') and prior.ledger_read and octet_length(body) between 1 and 262144)
       or (body is null and (outcome in ('BLOCKED','UNAVAILABLE') or (outcome='RETRY' and prior.slot=1))) then
      update aos_daily.runs r set status=outcome,report=body where r.owner_uid=policy.owner_uid
        and r.day=$2 and r.slot=prior.slot;
      return to_jsonb(outcome);
    end if;
  end if;
  raise insufficient_privilege;
end $$;
revoke all on function public.aos_daily_worker_v1(text,date,uuid,date,text,text)
  from public, anon, authenticated, service_role;
grant execute on function public.aos_daily_worker_v1(text,date,uuid,date,text,text) to anon;

create function public.aos_daily_latest_v1() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  owner_id uuid := auth.uid();
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=owner_id) then
    raise insufficient_privilege;
  end if;
  return (select jsonb_build_object('day',day,'status',
      case when status='RUNNING' and aos_daily.local_time()>=started+interval '15 minutes'
        then 'INTERRUPTED' else status end,'report',report)
    from aos_daily.runs where owner_uid=owner_id order by day desc,slot desc limit 1);
end $$;
revoke all on function public.aos_daily_latest_v1() from public, anon, authenticated, service_role;
grant execute on function public.aos_daily_latest_v1() to authenticated;
commit;

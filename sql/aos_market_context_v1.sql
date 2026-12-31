begin;
create table aos_close.context_data (
  day date not null,
  source text not null check (source in ('BFI82U','CBC')),
  figures text[] not null,
  response bytea not null check (octet_length(response) between 1 and 524288),
  response_sha256 text generated always as (encode(sha256(response),'hex')) stored,
  stored_at timestamptz not null default statement_timestamp(),
  primary key (day,source)
);
alter table aos_close.context_data enable row level security;
revoke all on aos_close.context_data from public, anon, authenticated, service_role, aos_close_writer;

create function aos_close.context_store(target date, kind text, vals text[], raw bytea)
returns text language plpgsql security definer set search_path='' as $$
begin
  if target is distinct from (statement_timestamp() at time zone 'Asia/Taipei')::date
    or kind is null or kind not in ('BFI82U','CBC') then raise exception 'INVALID_CONTEXT'; end if;
  if exists(select from aos_close.context_data where day=target and source=kind) then return 'PRESENT'; end if;
  if vals is null then
    return case when exists(select from aos_close.reports where market_day=target and status='NO_PUBLICATION')
      or extract(isodow from target)>5 then 'CLOSED' else 'MISSING' end;
  end if;
  if array_ndims(vals) is distinct from 1 or array_lower(vals,1) <> 1 or array_position(vals,null) is not null or
    (case when kind='CBC' then cardinality(vals) <> 1 or vals[1] !~ '^[1-9][0-9]{0,2}[.][0-9]{3}$'
    else cardinality(vals) <> 4 or exists(select from unnest(vals) v where v !~ '^-?[0-9]{1,18}$')
      or vals[1]::numeric+vals[2]::numeric+vals[3]::numeric <> vals[4]::numeric end)
    then raise exception 'INVALID_VALUES'; end if;
  insert into aos_close.context_data(day,source,figures,response) values(target,kind,vals,raw)
    on conflict do nothing;
  return case when found then 'STORED' else 'PRESENT' end;
end $$;
revoke all on function aos_close.context_store(date,text,text[],bytea) from public,anon,authenticated,service_role;
grant execute on function aos_close.context_store(date,text,text[],bytea) to aos_close_writer;

create function public.aos_debate_close_v2() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  observed date;
  report text;
  digest text;
  idx text[];
  flow text[];
begin
  if not exists (select 1 from public.price_reader_owner_v105 where id = 1 and owner_uid = auth.uid()) then
    raise insufficient_privilege;
  end if;
  select market_day,brief,manifest::jsonb->>'report_sha256' into observed,report,digest
    from aos_close.reports where market_day between today-14 and today
      and stored_at<=statement_timestamp() and status='PUBLISHED'
    order by market_day desc limit 1;
  if not found or digest is distinct from encode(sha256(convert_to(report,'UTF8')),'hex') then return null; end if;
  select array_agg(line) filter (where line like '加權指數收盤 %'),
         array_agg(line) filter (where line like '上櫃三大法人買賣超 %')
    into idx, flow from unnest(string_to_array(report, E'\n')) as t(line);
  if cardinality(idx) is distinct from 1 or cardinality(flow) is distinct from 1
    or idx[1] !~ '^加權指數收盤 [0-9]{1,9}([.][0-9]{1,6})? 點$'
    or flow[1] !~ '^上櫃三大法人買賣超 [+-][0-9]{1,3}(,[0-9]{3}){0,5} 元$'
    then return null; end if;
  return jsonb_build_object('day',observed,
    'closed',exists(select from aos_close.reports where market_day=today and status='NO_PUBLICATION' and stored_at<=statement_timestamp()),
    'context',coalesce((select jsonb_object_agg(source,jsonb_build_object('day',day,'values',figures))
      from (select distinct on (source) source,day,figures from aos_close.context_data
            where day between today-14 and today and stored_at<=statement_timestamp() order by source,day desc) recent),'{}'::jsonb),
    'twse',idx[1],'tpex',flow[1]);
end $$;
revoke all on function public.aos_debate_close_v2() from public, anon, authenticated, service_role, aos_close_writer;
grant execute on function public.aos_debate_close_v2() to authenticated;
commit;

-- PRICE 1.0.1: one latest-good snapshot, no time series, no NAV or settings writes.
begin;
create table if not exists public.price_snapshot_v100 (
 id integer primary key check (id=1),
 source_sha256 text not null check (source_sha256 ~ '^[a-f0-9]{64}$'),
 fetched_at timestamptz not null,
 prices jsonb not null check (jsonb_typeof(prices)='object' and octet_length(prices::text)<=32768),
 quote_count integer not null check (quote_count between 1 and 512),
 source_time_verified boolean not null default false check (not source_time_verified)
);
alter table public.price_snapshot_v100 enable row level security;
revoke all on public.price_snapshot_v100 from public,anon,authenticated;
grant select,insert,update on public.price_snapshot_v100 to service_role;

create or replace function public.price_sync_source_v100()
returns jsonb language sql stable security invoker set search_path='' set statement_timeout='5s' as $$
 select jsonb_build_object('sheet_url',settings->>'sheetUrl',
 'source_sha256',encode(sha256(convert_to(settings->>'sheetUrl','UTF8')),'hex'),
 'started_at',statement_timestamp())
 from public.portfolio_db where id=1 and nullif(settings->>'sheetUrl','') is not null
$$;

-- Serialize publications. Bind to current configuration and server-issued
-- start timestamp; never replace a more recent successful snapshot.
create or replace function public.price_publish_v100(
 p_source_sha256 text,p_started_at timestamptz,p_prices jsonb
) returns jsonb language plpgsql security invoker set search_path='' set statement_timeout='5s' as $$
declare source_hash text; n integer; prior timestamptz; prior_hash text; prior_prices jsonb;
begin
 if p_started_at is null or p_started_at>clock_timestamp() or p_started_at<clock_timestamp()-interval '90 seconds'
 or p_source_sha256 is null or p_source_sha256 !~ '^[a-f0-9]{64}$'
 or jsonb_typeof(p_prices) is distinct from 'object'
 or octet_length(p_prices::text)>32768 then
 return jsonb_build_object('status','BLOCKED'); end if;
 select count(*) into n from jsonb_each(p_prices);
 if n not between 1 and 512 then return jsonb_build_object('status','BLOCKED'); end if;
 if exists(select 1 from jsonb_each(p_prices) e(k,v)
   where k !~ '^[A-Z0-9][A-Z0-9.:-]{0,31}$'
   or case when jsonb_typeof(v)='number' then (v::text)::numeric<=0 or (v::text)::numeric>1000000000 else true end)
 then return jsonb_build_object('status','BLOCKED'); end if;
 -- Parent row lock makes a concurrent sheet configuration edit serialize.
 select encode(sha256(convert_to(settings->>'sheetUrl','UTF8')),'hex')
 into source_hash from public.portfolio_db where id=1 for update;
 if source_hash is distinct from p_source_sha256 then return jsonb_build_object('status','SOURCE_CHANGED'); end if;
 select fetched_at,source_sha256,prices into prior,prior_hash,prior_prices from public.price_snapshot_v100 where id=1;
 if prior is not null and p_started_at<=prior then return jsonb_build_object('status','STALE_WRITE_BLOCKED'); end if;
 -- A truncated response must not erase previously seen keys from the same sheet.
 if prior_hash=p_source_sha256 and exists(select 1 from jsonb_object_keys(prior_prices) k where not(p_prices ? k))
 then return jsonb_build_object('status','QUOTE_COVERAGE_SHRANK'); end if;
 insert into public.price_snapshot_v100(id,source_sha256,fetched_at,prices,quote_count)
 values(1,p_source_sha256,p_started_at,p_prices,n)
 on conflict(id) do update set source_sha256=excluded.source_sha256,fetched_at=excluded.fetched_at,
 prices=excluded.prices,quote_count=excluded.quote_count;
 return jsonb_build_object('status','PUBLISHED','quote_count',n);
end; $$;
revoke all on function public.price_sync_source_v100() from public,anon,authenticated;
grant execute on function public.price_sync_source_v100() to service_role;
revoke all on function public.price_publish_v100(text,timestamptz,jsonb) from public,anon,authenticated;
grant execute on function public.price_publish_v100(text,timestamptz,jsonb) to service_role;
commit;
notify pgrst,'reload schema';

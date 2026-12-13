-- PRICE 1.0.5 owner-bound read-only access; no legacy policy changes.
begin;
create table public.price_reader_owner_v105 (
 id integer primary key check(id=1),
 owner_uid uuid not null references auth.users(id)
);
alter table public.price_reader_owner_v105 enable row level security;
revoke all on public.price_reader_owner_v105 from public,anon,authenticated,service_role;
grant select on public.price_reader_owner_v105 to authenticated;
create policy price_reader_own_v105 on public.price_reader_owner_v105 for select to authenticated
using (owner_uid=(select auth.uid()));

-- Only bind when the operator-reviewed singleton Auth account also owns
-- every existing AGENT telemetry record. No dynamic reassignment on reads.
do $$
declare uid uuid;
begin
 if (select count(*) from auth.users)<>1 then raise exception 'PRICE_OWNER_REVIEW_REQUIRED'; end if;
 select id into uid from auth.users where email_confirmed_at is not null and deleted_at is null;
 if uid is null or not exists(select 1 from public.agent_research_telemetry_v1861 where owner_id=uid)
 or exists(select 1 from public.agent_research_telemetry_v1861 where owner_id is distinct from uid)
 then raise exception 'PRICE_OWNER_REVIEW_REQUIRED'; end if;
 insert into public.price_reader_owner_v105(id,owner_uid) values(1,uid);
end $$;

grant select on public.price_snapshot_v100 to authenticated;
create policy price_snapshot_owner_read_v105 on public.price_snapshot_v100 for select to authenticated
using (
 exists(select 1 from public.price_reader_owner_v105 o where o.id=1 and o.owner_uid=(select auth.uid()))
 and fetched_at<=statement_timestamp()
 and fetched_at>=statement_timestamp()-interval '15 minutes'
 and exists(select 1 from public.portfolio_db p where p.id=1
   and price_snapshot_v100.source_sha256=encode(sha256(convert_to(p.settings->>'sheetUrl','UTF8')),'hex'))
);
create function public.price_read_v105()
returns jsonb language sql stable security invoker set search_path='' set statement_timeout='5s' as $$
 select jsonb_build_object('version','PRICE_V105','fetched_at',fetched_at,
 'source_sha256',source_sha256,'quote_count',quote_count,'prices',prices,
 'source_time_verified',source_time_verified)
 from public.price_snapshot_v100 where id=1
$$;
revoke all on function public.price_read_v105() from public,anon,authenticated;
grant execute on function public.price_read_v105() to authenticated;
commit;
notify pgrst,'reload schema';

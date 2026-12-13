-- PRICE 1.1.3: service-only atomic claim, one attempt per five minutes.
-- Caller UID must come from verified Auth /user response, not request body.
begin;
create table public.price_demand_gate_v113 (
 id integer primary key check (id=1),
 last_attempt_at timestamptz
);
alter table public.price_demand_gate_v113 enable row level security;
revoke all on public.price_demand_gate_v113 from public,anon,authenticated;
grant select,update on public.price_demand_gate_v113 to service_role;
insert into public.price_demand_gate_v113(id) values(1);
grant select on public.price_reader_owner_v105 to service_role;

create function public.price_demand_claim_v113(p_verified_uid uuid)
returns jsonb language plpgsql security invoker set search_path='' set statement_timeout='5s' as $$
declare prior timestamptz; now_at timestamptz; source jsonb; last_good timestamptz;
begin
 if p_verified_uid is null or not exists(
   select 1 from public.price_reader_owner_v105 where id=1 and owner_uid=p_verified_uid)
 then return jsonb_build_object('status','FORBIDDEN'); end if;
 select last_attempt_at into prior from public.price_demand_gate_v113 where id=1 for update;
 if not found then return jsonb_build_object('status','BLOCKED'); end if;
 now_at:=clock_timestamp();
 source:=public.price_sync_source_v100();
 if source is null or nullif(source->>'sheet_url','') is null
 then return jsonb_build_object('status','BLOCKED'); end if;
 select fetched_at into last_good from public.price_snapshot_v100
 where id=1 and source_sha256=source->>'source_sha256';
 if last_good between now_at-interval '5 minutes' and now_at then
 return jsonb_build_object('status','CACHED'); end if;
 if prior is not null and prior>now_at-interval '5 minutes' then
 return jsonb_build_object('status','THROTTLED'); end if;
 update public.price_demand_gate_v113 set last_attempt_at=now_at where id=1;
 -- Timestamp comes from server; commit the claim before outbound work.
 return jsonb_build_object('status','CLAIMED','source',source||jsonb_build_object('started_at',now_at));
end; $$;
revoke all on function public.price_demand_claim_v113(uuid) from public,anon,authenticated;
grant execute on function public.price_demand_claim_v113(uuid) to service_role;
commit;
notify pgrst,'reload schema';

-- AGENT 1.8.0.5: server-only quota and usage ledger; no portfolio modifications.
begin;
create table if not exists public.agent_gemini_usage_v1805 (
 request_id uuid primary key,
 owner_id uuid not null,
 reserved_at timestamptz not null default clock_timestamp(),
 action text not null check (action in ('generate','test')),
 model text not null check (model in ('gemini-2.5-flash','gemini-3.8-flash','gemini-4-hydrogen','gemini-4-neon')),
 status text not null default 'RESERVED' check (status in ('RESERVED','COMPLETED','REJECTED','UNKNOWN')),
 input_tokens integer check (input_tokens>=0),
 output_tokens integer check (output_tokens>=0),
 thought_tokens integer check (thought_tokens>=0)
);
alter table public.agent_gemini_usage_v1805 enable row level security;
revoke all on public.agent_gemini_usage_v1805 from public, anon, authenticated;
grant select,insert,update on public.agent_gemini_usage_v1805 to service_role;
create index if not exists agent_gemini_usage_v1805_owner_time on public.agent_gemini_usage_v1805(owner_id,reserved_at);
create or replace function public.agent_gemini_reserve_v1805(p_owner uuid,p_request uuid,p_day_limit integer,p_month_limit integer,p_action text,p_model text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare d integer; m integer; now_utc timestamp;
begin
 if p_owner is null or p_day_limit is null or p_month_limit is null or p_day_limit not between 1 and 30 or p_month_limit not between 1 and 300 or p_action is null or p_action not in ('status','test','generate') then raise exception 'invalid quota input'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('agent_gemini_v1805:'||p_owner::text,0));
 now_utc:=pg_catalog.clock_timestamp() at time zone 'UTC';
 select count(*) into d from public.agent_gemini_usage_v1805 where owner_id=p_owner and reserved_at >= (pg_catalog.date_trunc('day',now_utc) at time zone 'UTC');
 select count(*) into m from public.agent_gemini_usage_v1805 where owner_id=p_owner and reserved_at >= (pg_catalog.date_trunc('month',now_utc) at time zone 'UTC');
 if d>=p_day_limit or m>=p_month_limit then return jsonb_build_object('allowed',false,'day_used',d,'month_used',m); end if;
 if p_request is not null then
  if p_action not in ('generate','test') then raise exception 'invalid action'; end if;
  insert into public.agent_gemini_usage_v1805(request_id,owner_id,action,model) values(p_request,p_owner,p_action,p_model);
  d:=d+1;m:=m+1;
 end if;
 return jsonb_build_object('allowed',true,'day_used',d,'month_used',m);
end;
$fn$;
revoke all on function public.agent_gemini_reserve_v1805(uuid,uuid,integer,integer,text,text) from public,anon,authenticated;
grant execute on function public.agent_gemini_reserve_v1805(uuid,uuid,integer,integer,text,text) to service_role;
commit;
notify pgrst,'reload schema';

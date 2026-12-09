-- Independent AI-only research, never a human decision. Apply after v1812.
begin;
create table if not exists public.agent_shadow_run_v183 (
 run_id uuid primary key default gen_random_uuid(),
 owner_id uuid not null,
 nav_date date not null check(extract(isodow from nav_date)=6),
 source_hash text not null check(source_hash ~ '^[0-9a-f]{64}$'),
 policy_version text not null check(policy_version='SHADOW_FIXED_TARGET_V1'),
 model text not null,
 context jsonb not null check(jsonb_typeof(context)='object'),
 status text not null default 'READY' check(status in ('READY','CALLING','PASS','FAIL','UNCONFIRMED')),
 created_at timestamptz not null default clock_timestamp(),
 claimed_at timestamptz,
 audit_request_id uuid references public.agent_gemini_usage_v1805(request_id),
 selection jsonb,
 reason text,
 unique(owner_id,nav_date),
 unique(audit_request_id)
);
create table if not exists public.agent_shadow_registry_v187 (
 run_id uuid primary key references public.agent_shadow_run_v183(run_id),
 owner_id uuid not null,
 registered_at timestamptz not null default clock_timestamp(),
 spec jsonb not null check(jsonb_typeof(spec)='object')
);
create table if not exists public.agent_shadow_outcome_v187 (
 run_id uuid not null references public.agent_shadow_registry_v187(run_id),
 owner_id uuid not null,
 horizon_weeks integer not null check(horizon_weeks in (4,13)),
 published_at timestamptz not null default clock_timestamp(),
 result jsonb not null check(jsonb_typeof(result)='object'),
 primary key(run_id,horizon_weeks)
);
alter table public.agent_shadow_run_v183 enable row level security;
alter table public.agent_shadow_registry_v187 enable row level security;
alter table public.agent_shadow_outcome_v187 enable row level security;
revoke all on public.agent_shadow_run_v183,public.agent_shadow_registry_v187,public.agent_shadow_outcome_v187 from public,anon,authenticated,service_role;
grant select,insert,update on public.agent_shadow_run_v183 to service_role;
grant select,insert on public.agent_shadow_registry_v187,public.agent_shadow_outcome_v187 to service_role;
-- Enforce one paid weekly claim, and a separate monthly ceiling of five (UTC).
create or replace function public.agent_shadow_claim_v183(p_owner uuid,p_run uuid,p_model text)
returns boolean language plpgsql security invoker set search_path='' as $fn$
declare n integer;
begin
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('agent_shadow_v183:'||p_owner::text,0));
 select count(*) into n from public.agent_shadow_run_v183 where owner_id=p_owner and claimed_at>= (pg_catalog.date_trunc('month',pg_catalog.clock_timestamp() at time zone 'UTC') at time zone 'UTC');
 if n>=5 then return false;end if;
 update public.agent_shadow_run_v183 set status='CALLING',claimed_at=pg_catalog.clock_timestamp() where owner_id=p_owner and run_id=p_run and model=p_model and status='READY';
 return found;
end;
$fn$;
revoke all on function public.agent_shadow_claim_v183(uuid,uuid,text) from public,anon,authenticated;
grant execute on function public.agent_shadow_claim_v183(uuid,uuid,text) to service_role;
commit;
notify pgrst,'reload schema';

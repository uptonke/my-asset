-- AGENT 1.7.2: optional prospective hypothetical scenario registry.
-- Requires cro_decision_log_v160. No trade or portfolio writes.
begin;
create or replace function public.cro_scenario_spec_valid_v172(p jsonb)
returns boolean language plpgsql immutable security invoker set search_path='' as $fn$
declare a jsonb; ids text[]:='{}'; b int:=0; c int:=0; x int; y int; ticker text;
begin
 if jsonb_typeof(p) is distinct from 'object' or (p-array['assets','cost_bps','rationale'])<>'{}'::jsonb
 or jsonb_typeof(p->'assets') is distinct from 'array' or jsonb_typeof(p->'cost_bps') is distinct from 'number'
 or coalesce(p->>'cost_bps','') !~ '^[0-9]{1,4}$' or (p->>'cost_bps')::int>1000
 or jsonb_typeof(p->'rationale') is distinct from 'string' or char_length(btrim(p->>'rationale')) not between 1 and 2000
 or octet_length(p::text)>32768 then return false; end if;
 if jsonb_array_length(p->'assets') not between 1 and 40 then return false; end if;
 for a in select value from jsonb_array_elements(p->'assets') loop
  if jsonb_typeof(a) is distinct from 'object' or (a-array['id','currency','baseline_bps','alternative_bps'])<>'{}'::jsonb
   or jsonb_typeof(a->'id') is distinct from 'string' or coalesce(a->>'id','') !~ '^[A-Z0-9][A-Z0-9._^=-]{0,39}$'
   or coalesce(a->>'currency','') not in ('TWD','USD')
   or (a->>'id'='CASH_TWD' and a->>'currency'<>'TWD')
   or jsonb_typeof(a->'baseline_bps') is distinct from 'number' or jsonb_typeof(a->'alternative_bps') is distinct from 'number'
   or coalesce(a->>'baseline_bps','') !~ '^[0-9]{1,5}$' or coalesce(a->>'alternative_bps','') !~ '^[0-9]{1,5}$'
  then return false; end if;
  ticker:=a->>'id';x:=(a->>'baseline_bps')::int;y:=(a->>'alternative_bps')::int;
  if ticker=any(ids) or x>10000 or y>10000 or x+y=0 then return false; end if;
  ids:=array_append(ids,ticker);b:=b+x;c:=c+y;
 end loop;
 return b=10000 and c=10000;
end;
$fn$;
revoke all on function public.cro_scenario_spec_valid_v172(jsonb) from public,anon,authenticated;
grant execute on function public.cro_scenario_spec_valid_v172(jsonb) to authenticated;
create table if not exists public.cro_counterfactual_registry_v172 (
 user_id uuid not null,
 review_client_generated_at timestamptz not null,
 decision_recorded_at timestamptz not null,
 registered_at timestamptz not null default clock_timestamp(),
 spec jsonb not null check (public.cro_scenario_spec_valid_v172(spec)),
 primary key(user_id,review_client_generated_at,decision_recorded_at),
 foreign key(user_id,review_client_generated_at,decision_recorded_at)
 references public.cro_decision_log_v160(user_id,review_client_generated_at,recorded_at) on delete cascade,
 check (registered_at>=decision_recorded_at)
);
alter table public.cro_counterfactual_registry_v172 enable row level security;
revoke all on public.cro_counterfactual_registry_v172 from public,anon,authenticated;
grant select on public.cro_counterfactual_registry_v172 to authenticated;
grant insert(user_id,review_client_generated_at,decision_recorded_at,spec) on public.cro_counterfactual_registry_v172 to authenticated;
drop policy if exists cro_scenario_read_own on public.cro_counterfactual_registry_v172;
create policy cro_scenario_read_own on public.cro_counterfactual_registry_v172 for select to authenticated using ((select auth.uid())=user_id);
drop policy if exists cro_scenario_append_own on public.cro_counterfactual_registry_v172;
create policy cro_scenario_append_own on public.cro_counterfactual_registry_v172 for insert to authenticated with check (
 (select auth.uid())=user_id and exists (
  select 1 from public.cro_decision_log_v160 d
  where d.user_id=(select auth.uid()) and d.review_client_generated_at=cro_counterfactual_registry_v172.review_client_generated_at
  and d.recorded_at=cro_counterfactual_registry_v172.decision_recorded_at and d.recorded_at<=cro_counterfactual_registry_v172.registered_at
 )
);
commit;
notify pgrst,'reload schema';

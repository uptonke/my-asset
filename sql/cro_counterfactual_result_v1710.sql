-- Optional AGENT 1.7.6–1.7.10 private worker output.
-- Requires v172 and v103 archive. Explicit single-portfolio owner configuration in worker.
begin;
create table if not exists public.cro_counterfactual_result_v1710(
 user_id uuid not null,
 review_client_generated_at timestamptz not null,
 decision_recorded_at timestamptz not null,
 horizon_weeks integer not null check (horizon_weeks in (4,13)),
 published_at timestamptz not null default clock_timestamp(),
 result jsonb not null,
 primary key(user_id,review_client_generated_at,decision_recorded_at,horizon_weeks),
 foreign key(user_id,review_client_generated_at,decision_recorded_at)
 references public.cro_counterfactual_registry_v172(user_id,review_client_generated_at,decision_recorded_at) on delete cascade,
 check (jsonb_typeof(result)='object' and octet_length(result::text)<=32768),
 check ((result->>'version' is not distinct from '1.7.10') and
  (result->>'protocol' is not distinct from 'FIRST_WEEK_VINTAGE_V1') and
  (result->>'research_only' is not distinct from 'true') and
  (result->>'execution_permission' is not distinct from 'false') and
  (result->>'causal_attribution' is not distinct from 'false') and
  (result->>'actual_cost_certified' is not distinct from 'false') and
  (result->>'actual_baseline_certified' is not distinct from 'false') and
  (result->>'horizon_weeks' is not distinct from horizon_weeks::text) and
  coalesce(result->>'status','') in ('ARCHIVED_PROXY_RESEARCH_ONLY','UNAVAILABLE'))
);
alter table public.cro_counterfactual_result_v1710 enable row level security;
revoke all on public.cro_counterfactual_result_v1710 from public,anon,authenticated,service_role;
grant select on public.cro_counterfactual_result_v1710 to authenticated,service_role;
grant insert(user_id,review_client_generated_at,decision_recorded_at,horizon_weeks,result) on public.cro_counterfactual_result_v1710 to service_role;
drop policy if exists cro_cf_result_read_own on public.cro_counterfactual_result_v1710;
create policy cro_cf_result_read_own on public.cro_counterfactual_result_v1710 for select to authenticated using ((select auth.uid())=user_id);
-- No general authenticated archive access; no result INSERT/UPDATE/DELETE grant to browser.
commit;
notify pgrst,'reload schema';

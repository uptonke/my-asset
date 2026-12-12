-- Manual deployment after CI. Additive, same row/transaction and existing owner RLS.
-- No existing rows backfilled, no grants changed, no new RPC or table.
begin;
alter table public.agent_research_telemetry_v1861
 add column if not exists research_detail_v191 jsonb;
alter table public.agent_research_telemetry_v1861
 drop constraint if exists agent_research_detail_v191_check;
alter table public.agent_research_telemetry_v1861
 add constraint agent_research_detail_v191_check check (
 research_detail_v191 is null or (
 lane='SHADOW' and mode='DRY_RUN'
 and jsonb_typeof(research_detail_v191)='object'
 -- Only the bounded, research-only 1.9.5 cash receipt receives extra space.
 and octet_length(research_detail_v191::text)<=case when (
   coalesce(research_detail_v191#>>'{health,cash_reconciliation,version}'='CRO_CASH_RECONCILIATION_V195',false)
   and coalesce(research_detail_v191#>'{health,cash_reconciliation,research_only}'='true'::jsonb,false)
   and coalesce(research_detail_v191#>'{health,cash_reconciliation,execution_permission}'='false'::jsonb,false)
   and coalesce(research_detail_v191#>'{health,cash_reconciliation,ranking_permission}'='false'::jsonb,false)
   and coalesce(research_detail_v191#>'{health,cash_reconciliation,ledger_write_permission}'='false'::jsonb,false)
 ) then 32768 else 16384 end
 and coalesce(research_detail_v191->>'version'='CRO_RESEARCH_DETAIL_V1918',false)
 and coalesce(research_detail_v191->>'nav_date'=health->>'nav_date',false)
 and coalesce(jsonb_typeof(research_detail_v191->'health')='object',false)
 and coalesce(research_detail_v191->'health'->>'nav_date'=health->>'nav_date',false)
 and research_detail_v191->'health' ? 'cross_module_preview'
 and research_detail_v191->'health' ? 'cro_review_preview'
 and coalesce(research_detail_v191->'selection'->>'contract'='CRO_REVIEW_SELECTION_V191',false)
 and coalesce(research_detail_v191->'selection'->'provider_permission'='false'::jsonb,false)
 and coalesce(research_detail_v191->'selection'->'execution_permission'='false'::jsonb,false)
 ));
-- Independent bounded module, same immutable owner-scoped receipt row.
alter table public.agent_research_telemetry_v1861
 add column if not exists stat_uncertainty_v197 jsonb;
alter table public.agent_research_telemetry_v1861
 drop constraint if exists agent_stat_uncertainty_v197_check;
alter table public.agent_research_telemetry_v1861
 add constraint agent_stat_uncertainty_v197_check check (
 stat_uncertainty_v197 is null or (
 lane='SHADOW' and mode='DRY_RUN' and status='PASS'
 and research_detail_v191 is not null
 and jsonb_typeof(stat_uncertainty_v197)='object'
 and octet_length(stat_uncertainty_v197::text)<=16384
 and coalesce(stat_uncertainty_v197->>'version'='CRO_STAT_UNCERTAINTY_V197',false)
 and coalesce(stat_uncertainty_v197->>'nav_date'=health->>'nav_date',false)
 and coalesce(stat_uncertainty_v197->>'run_id'=run_id,false)
 and coalesce(stat_uncertainty_v197->'run_attempt'=to_jsonb(run_attempt),false)
 and coalesce(jsonb_typeof(research_detail_v191#>'{health,nav_research_lanes}')='object',false)
 and coalesce(stat_uncertainty_v197->'detail_sha256'=research_detail_v191#>'{health,nav_research_lanes,detail_sha256}',false)
 and coalesce(stat_uncertainty_v197->'research_only'='true'::jsonb,false)
 and coalesce(stat_uncertainty_v197->'ranking_permission'='false'::jsonb,false)
 and coalesce(stat_uncertainty_v197->'execution_permission'='false'::jsonb,false)
 and coalesce(stat_uncertainty_v197->'ledger_write_permission'='false'::jsonb,false)
 and coalesce(stat_uncertainty_v197->'pit_permission'='false'::jsonb,false)
 and coalesce(jsonb_typeof(stat_uncertainty_v197->'rows')='array',false)
 ));
-- Structured evidence quality; existing immutable owner-only receipt.
alter table public.agent_research_telemetry_v1861 add column if not exists decision_quality_v198 jsonb;
alter table public.agent_research_telemetry_v1861 drop constraint if exists agent_decision_quality_v198_check;
alter table public.agent_research_telemetry_v1861 add constraint agent_decision_quality_v198_check check (
 decision_quality_v198 is null or (
 lane='SHADOW' and mode='DRY_RUN' and status='PASS' and research_detail_v191 is not null
 and octet_length(decision_quality_v198::text)<=16384
 and coalesce(decision_quality_v198->>'version'='CRO_DECISION_QUALITY_V198',false)
 and coalesce(decision_quality_v198->>'run_id'=run_id,false)
 and coalesce(decision_quality_v198->'run_attempt'=to_jsonb(run_attempt),false)
 and coalesce(decision_quality_v198->>'nav_date'=health->>'nav_date',false)
 and coalesce(decision_quality_v198->'research_only'='true'::jsonb,false)
 and coalesce(decision_quality_v198->'ranking_permission'='false'::jsonb,false)
 and coalesce(decision_quality_v198->'execution_permission'='false'::jsonb,false)
 and coalesce(decision_quality_v198->'ledger_write_permission'='false'::jsonb,false)
 and coalesce(decision_quality_v198->'pit_permission'='false'::jsonb,false)
 ));
commit;
notify pgrst,'reload schema';

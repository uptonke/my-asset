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
-- First prospective research cohort per NAV date, bounded immutable owner-only receipts.
alter table public.agent_research_telemetry_v1861 add column if not exists prospective_v199 jsonb;
alter table public.agent_research_telemetry_v1861 drop constraint if exists agent_prospective_v199_check;
alter table public.agent_research_telemetry_v1861 add constraint agent_prospective_v199_check check (
 prospective_v199 is null or (
 lane='SHADOW' and mode='DRY_RUN' and status='PASS' and decision_quality_v198 is not null
 and jsonb_typeof(prospective_v199)='object'
 and octet_length(prospective_v199::text)<=49152
 and coalesce(prospective_v199->>'version'='CRO_PROSPECTIVE_V199',false)
 and coalesce(prospective_v199->>'nav_date'=health->>'nav_date',false)
 and coalesce(prospective_v199->>'run_id'=run_id,false)
 and coalesce(prospective_v199->'run_attempt'=to_jsonb(run_attempt),false)
 and coalesce(prospective_v199->>'quality_trial_key'=decision_quality_v198->>'trial_key',false)
 and coalesce(prospective_v199->'research_only'='true'::jsonb,false)
 and coalesce(prospective_v199->'ranking_permission'='false'::jsonb,false)
 and coalesce(prospective_v199->'execution_permission'='false'::jsonb,false)
 and coalesce(prospective_v199->'ledger_write_permission'='false'::jsonb,false)
 and coalesce(prospective_v199->'pit_permission'='false'::jsonb,false)
 and coalesce(jsonb_typeof(prospective_v199->'registration') in ('null','object'),false)
 and (prospective_v199->'registration'='null'::jsonb or (
  coalesce(prospective_v199#>>'{registration,nav_date}'=health->>'nav_date',false)
  and coalesce(prospective_v199#>>'{registration,run_id}'=run_id,false)
  and coalesce(prospective_v199#>'{registration,run_attempt}'=to_jsonb(run_attempt),false)
  and coalesce(prospective_v199#>>'{registration,trial_key}'=decision_quality_v198->>'trial_key',false)
 ))
 ));
create unique index if not exists agent_prospective_v199_cohort_once
 on public.agent_research_telemetry_v1861(owner_id,(prospective_v199#>>'{registration,nav_date}'))
 where jsonb_typeof(prospective_v199->'registration')='object';
-- Automatic research slot claim is append-only and owner-scoped; a failed attempt is not retried.
create table if not exists public.agent_auto_slot_claim_v1910 (
 owner_id uuid not null, slot_date date not null check (extract(isodow from slot_date)=6),
 run_id text not null check (run_id ~ '^[0-9]{1,20}$'),
 run_attempt integer not null check (run_attempt between 1 and 1000),
 trigger text not null check (trigger in ('schedule','workflow_run')),
 claimed_at timestamptz not null default now(),
 primary key(owner_id,slot_date)
);
alter table public.agent_auto_slot_claim_v1910 enable row level security;
revoke all on public.agent_auto_slot_claim_v1910 from public,anon,authenticated,service_role;
grant select on public.agent_auto_slot_claim_v1910 to authenticated;
grant select,insert on public.agent_auto_slot_claim_v1910 to service_role;
drop policy if exists agent_auto_slot_owner_read on public.agent_auto_slot_claim_v1910;
create policy agent_auto_slot_owner_read on public.agent_auto_slot_claim_v1910 for select to authenticated using ((select auth.uid())=owner_id);
alter table public.agent_research_telemetry_v1861 add column if not exists autonomous_guard_v1910 jsonb;
alter table public.agent_research_telemetry_v1861 drop constraint if exists agent_autonomous_guard_v1910_check;
alter table public.agent_research_telemetry_v1861 add constraint agent_autonomous_guard_v1910_check check (
 autonomous_guard_v1910 is null or (
 lane='SHADOW' and mode='DRY_RUN'
 and jsonb_typeof(autonomous_guard_v1910)='object'
 and octet_length(autonomous_guard_v1910::text)<=8192
 and coalesce(autonomous_guard_v1910->>'version'='CRO_AUTONOMOUS_GUARD_V1910',false)
 and coalesce(autonomous_guard_v1910->>'run_id'=run_id,false)
 and coalesce(autonomous_guard_v1910->'run_attempt'=to_jsonb(run_attempt),false)
 and coalesce(autonomous_guard_v1910->>'worker_status'=status,false)
 and coalesce(autonomous_guard_v1910->>'worker_reason'=reason,false)
 and coalesce(autonomous_guard_v1910->>'trigger' in ('manual','schedule','workflow_run'),false)
 and coalesce(autonomous_guard_v1910->'research_only'='true'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'ranking_permission'='false'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'execution_permission'='false'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'ledger_write_permission'='false'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'pit_permission'='false'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'provider_permission'='false'::jsonb,false)
 and coalesce(autonomous_guard_v1910->'automatic_retry_permission'='false'::jsonb,false)
 ));
commit;
notify pgrst,'reload schema';

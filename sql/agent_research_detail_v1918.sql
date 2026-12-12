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
commit;
notify pgrst,'reload schema';

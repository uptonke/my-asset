-- 1.3.1: run in Supabase SQL Editor after attribution_policy_v27.sql.
-- Only the service-role publication RPC gets a bounded timeout override.
-- No table, report, CAS predicate, trigger, security mode or grant changes.
begin;
alter function public.publish_performance_attribution_v27(bigint,jsonb,jsonb,jsonb,jsonb)
  set statement_timeout to '60s';
commit;
notify pgrst, 'reload schema';
notify pgrst, 'reload config';

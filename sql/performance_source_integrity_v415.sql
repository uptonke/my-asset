-- Run once in Supabase SQL Editor, after v2.7 policy migration.
begin;
create or replace function public.invalidate_performance_attribution()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
  if new.ledger_data::jsonb is distinct from old.ledger_data::jsonb
    or new.history_data::jsonb is distinct from old.history_data::jsonb then
    new.performance_attribution := null;
    if new.chaos_meta is not null then
      new.chaos_meta := new.chaos_meta::jsonb - 'alpha_regression';
    end if;
  elsif new.attribution_benchmark_policy is distinct from old.attribution_benchmark_policy then
    new.performance_attribution := null;
  end if;
  return new;
end;
$$;
-- Existing trigger remains attached; only replace its function.
-- Patch a single key under the same source snapshot, preserving other keys.
create or replace function public.publish_jensen_alpha_v415(
  p_row_id bigint,p_history jsonb,p_ledger jsonb,p_report jsonb
) returns boolean language plpgsql security invoker set search_path = ''
as $$
declare changed integer;
begin
  if jsonb_typeof(p_report) is distinct from 'object'
    or p_report->>'schema_version' is distinct from '3'
    or jsonb_typeof(p_report->'source_inputs') is distinct from 'object' then
    return false;
  end if;
  update public.portfolio_db
  set chaos_meta=coalesce(chaos_meta::jsonb,'{}'::jsonb) || jsonb_build_object('alpha_regression',p_report)
  where id=p_row_id and history_data::jsonb is not distinct from p_history
    and ledger_data::jsonb is not distinct from p_ledger
    and (chaos_meta is null or jsonb_typeof(chaos_meta::jsonb)='object');
  get diagnostics changed=row_count;
  return changed=1;
end;
$$;
revoke all on function public.publish_jensen_alpha_v415(bigint,jsonb,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.publish_jensen_alpha_v415(bigint,jsonb,jsonb,jsonb) to service_role;
-- Drop only legacy Jensen cache, not other metadata or source records.
update public.portfolio_db set chaos_meta=chaos_meta::jsonb - 'alpha_regression'
where id=1 and chaos_meta::jsonb ? 'alpha_regression'
  and (chaos_meta::jsonb->'alpha_regression'->>'schema_version') is distinct from '3';
commit;
notify pgrst,'reload schema';

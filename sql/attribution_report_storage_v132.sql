-- Report storage v1.3.2. Install in Supabase SQL Editor before deployment.
-- No existing report/source data are changed by installation.
begin;
create schema if not exists attribution_detail_private;
revoke all on schema attribution_detail_private from public,anon,authenticated;
grant usage on schema attribution_detail_private to authenticated,service_role;
create table if not exists attribution_detail_private.econometrics_latest (
  row_id bigint primary key references public.portfolio_db(id) on delete cascade,
  report_id uuid not null,
  detail jsonb not null check (jsonb_typeof(detail)='object')
);
alter table attribution_detail_private.econometrics_latest enable row level security;
revoke all on table attribution_detail_private.econometrics_latest from public,anon,authenticated;
grant select on table attribution_detail_private.econometrics_latest to authenticated;
grant select,insert,update,delete on table attribution_detail_private.econometrics_latest to service_role;
drop policy if exists matching_parent_report on attribution_detail_private.econometrics_latest;
create policy matching_parent_report on attribution_detail_private.econometrics_latest for select to authenticated using (
  exists(select 1 from public.portfolio_db p where p.id=econometrics_latest.row_id
    and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
    and p.performance_attribution->'financial_econometrics'->>'report_id'=econometrics_latest.report_id::text)
);
drop policy if exists service_access on attribution_detail_private.econometrics_latest;
create policy service_access on attribution_detail_private.econometrics_latest for all to service_role using (true) with check (true);

-- Same CAS, atomic update and detail replacement under the parent row lock.
create or replace function public.publish_performance_attribution_split_v132(
  p_row_id bigint,p_ledger jsonb,p_history jsonb,p_policy jsonb,p_report jsonb,p_report_id uuid,p_detail jsonb
) returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s'
as $$
declare changed integer;
begin
  if p_report_id is null or jsonb_typeof(p_report) is distinct from 'object'
    or jsonb_typeof(p_detail) is distinct from 'object'
    or p_report->'financial_econometrics'->>'storage' is distinct from 'SPLIT_V1'
    or p_report->'financial_econometrics'->>'report_id' is distinct from p_report_id::text
    or p_report->'financial_econometrics'->>'version' is distinct from p_detail->>'version'
    or p_report->'financial_econometrics'->>'status' is distinct from p_detail->>'status'
    or p_detail->'research_only' is distinct from 'true'::jsonb
    or p_detail->'execution_permission' is distinct from 'false'::jsonb then
    raise exception 'Invalid split report' using errcode='22023';
  end if;
  update public.portfolio_db set performance_attribution=p_report
  where id=p_row_id and ledger_data::jsonb is not distinct from p_ledger
    and history_data::jsonb is not distinct from p_history
    and attribution_benchmark_policy is not distinct from p_policy;
  get diagnostics changed=row_count;
  if changed<>1 then return false; end if;
  insert into attribution_detail_private.econometrics_latest(row_id,report_id,detail)
    values(p_row_id,p_report_id,p_detail)
    on conflict(row_id) do update set report_id=excluded.report_id,detail=excluded.detail;
  return true;
end;
$$;
revoke all on function public.publish_performance_attribution_split_v132(bigint,jsonb,jsonb,jsonb,jsonb,uuid,jsonb) from public,anon,authenticated;
grant execute on function public.publish_performance_attribution_split_v132(bigint,jsonb,jsonb,jsonb,jsonb,uuid,jsonb) to service_role;

-- The existing UI does not consume raw panel rows; omit from browser response.
create or replace function public.get_econometrics_detail_v132(p_row_id bigint,p_report_id uuid)
returns jsonb language sql stable security invoker set search_path='' set statement_timeout='60s'
as $$
  select case when jsonb_typeof(d.detail->'panel')='object'
    then jsonb_set(d.detail,'{panel}',(d.detail->'panel')-'rows')
    else d.detail end
  from attribution_detail_private.econometrics_latest d
  join public.portfolio_db p on p.id=d.row_id
  where d.row_id=p_row_id and d.report_id=p_report_id
    and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
    and p.performance_attribution->'financial_econometrics'->>'report_id'=d.report_id::text;
$$;
revoke all on function public.get_econometrics_detail_v132(bigint,uuid) from public,anon,authenticated;
grant execute on function public.get_econometrics_detail_v132(bigint,uuid) to authenticated,service_role;

create or replace function public.verify_econometrics_detail_v132(p_row_id bigint,p_report_id uuid)
returns text language sql stable security invoker set search_path='' set statement_timeout='60s'
as $$
  select d.detail::text from attribution_detail_private.econometrics_latest d
  join public.portfolio_db p on p.id=d.row_id
  where d.row_id=p_row_id and d.report_id=p_report_id
    and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
    and p.performance_attribution->'financial_econometrics'->>'report_id'=d.report_id::text;
$$;
revoke all on function public.verify_econometrics_detail_v132(bigint,uuid) from public,anon,authenticated;
grant execute on function public.verify_econometrics_detail_v132(bigint,uuid) to service_role;
commit;
notify pgrst,'reload schema';
notify pgrst,'reload config';

-- DB 1.1 archive pilot: service-only read access to sealed reports.
-- Review and deploy separately; no write/delete/cleanup behavior is changed.
begin;
create or replace function public.archive_econometrics_manifest_v110(p_row_id bigint,p_report_id uuid)
returns jsonb language sql stable security invoker set search_path='' set statement_timeout='60s' as $$
  select jsonb_build_object('row_id',s.row_id,'report_id',s.report_id,
    'part_count',s.part_count,'detail_bytes',s.detail_bytes,'detail_sha256',s.detail_sha256,
    'version',s.detail_version,'status',s.detail_status)
  from attribution_detail_private.econometrics_seals_v135 s
  join public.portfolio_db p on p.id=s.row_id
  where s.row_id=p_row_id and s.report_id=p_report_id
$$;
create or replace function public.archive_econometrics_part_v110(p_row_id bigint,p_report_id uuid,p_part_no integer)
returns text language sql stable security invoker set search_path='' set statement_timeout='60s' as $$
  select c.body from attribution_detail_private.econometrics_chunks c
  join attribution_detail_private.econometrics_seals_v135 s using(row_id,report_id)
  where c.row_id=p_row_id and c.report_id=p_report_id
    and c.part_no=p_part_no and p_part_no>=0 and p_part_no<s.part_count
$$;
revoke all on function public.archive_econometrics_manifest_v110(bigint,uuid) from public,anon,authenticated;
revoke all on function public.archive_econometrics_part_v110(bigint,uuid,integer) from public,anon,authenticated;
grant execute on function public.archive_econometrics_manifest_v110(bigint,uuid) to service_role;
grant execute on function public.archive_econometrics_part_v110(bigint,uuid,integer) to service_role;
commit;
notify pgrst,'reload schema';

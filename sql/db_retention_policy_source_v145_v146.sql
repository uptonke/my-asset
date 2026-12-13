-- DB 1.4.5/6: retain all archives; bound pending release queue; audit sources.
-- No deletion, new schedules, or changes to model parameters.
begin;
create or replace function public.db_archive_candidates_v140(p_row_id bigint)
returns jsonb language sql stable security invoker set search_path='' as $$
 with batches as (
  select c.report_id,count(*) n,sum(octet_length(c.body)) bytes,min(c.part_no) lo,max(c.part_no) hi,max(c.created_at) last_chunk
  from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id group by c.report_id
 ), candidates as (
  select s.report_id,s.detail_bytes,s.part_count,s.detail_sha256,s.sealed_at,
   attribution_detail_private.archive_objects_present_v140(s.row_id,s.report_id,s.part_count) as has_archive
  from attribution_detail_private.econometrics_seals_v135 s join batches b using(report_id)
  join public.portfolio_db p on p.id=s.row_id
  left join attribution_detail_private.archive_receipts_v140 r on r.row_id=s.row_id and r.report_id=s.report_id
  where s.row_id=p_row_id and b.n=s.part_count and b.bytes=s.detail_bytes and b.lo=0 and b.hi=s.part_count-1
   and p.performance_attribution->'financial_econometrics'->>'report_id' is not null
   and s.report_id::text<>p.performance_attribution->'financial_econometrics'->>'report_id'
   and greatest(b.last_chunk,s.sealed_at)<now()-interval '24 hours'
   and r.report_id is null
   -- The v142 release selector requires exactly one candidate. Do not strand
   -- multiple pending receipts by scheduling more exports before human release.
   and not exists(select 1 from attribution_detail_private.archive_receipts_v140 pending
     where pending.row_id=p_row_id and pending.deleted_at is null)
  order by s.sealed_at,s.report_id limit 1
 )
 select coalesce(jsonb_agg(to_jsonb(candidates)),'[]'::jsonb) from candidates
$$;

create or replace function public.db_retention_policy_v145(p_row_id bigint)
returns jsonb language sql stable security invoker set search_path='' as $$
 with batches as (
  select c.report_id,count(*) n,sum(octet_length(c.body)) bytes,min(c.part_no) lo,max(c.part_no) hi,max(c.created_at) last_chunk
  from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id group by c.report_id
 ), stats as (
  select count(*) filter(where s.report_id is null) as unsealed,
   count(*) filter(where s.report_id is not null and (b.n<>s.part_count or b.bytes<>s.detail_bytes or b.lo<>0 or b.hi<>s.part_count-1)) as shape_mismatch,
   count(*) filter(where s.report_id is not null and b.n=s.part_count and b.bytes=s.detail_bytes and b.lo=0 and b.hi=s.part_count-1
    and p.performance_attribution->'financial_econometrics'->>'report_id' is not null
    and b.report_id::text<>p.performance_attribution->'financial_econometrics'->>'report_id'
    and greatest(b.last_chunk,s.sealed_at)<now()-interval '24 hours'
    and r.report_id is null) as eligible_unregistered
  from batches b left join attribution_detail_private.econometrics_seals_v135 s on s.row_id=p_row_id and s.report_id=b.report_id
  left join attribution_detail_private.archive_receipts_v140 r on r.row_id=p_row_id and r.report_id=b.report_id
  left join public.portfolio_db p on p.id=p_row_id
 )
 select to_jsonb(stats)||jsonb_build_object(
 'minimum_age_hours',24,'max_pending',1,'storage_cap_bytes',800000000,
 'storage_retention','INDEFINITE_UNTIL_EXPLICIT_POLICY',
 'automatic_release',false,'automatic_storage_eviction',false,
 'pending',(select count(*) from attribution_detail_private.archive_receipts_v140 where row_id=p_row_id and deleted_at is null),
 'released',(select count(*) from attribution_detail_private.archive_receipts_v140 where row_id=p_row_id and deleted_at is not null),
 'missing_archive_objects',(select count(*) from attribution_detail_private.archive_receipts_v140 r where r.row_id=p_row_id and not attribution_detail_private.archive_objects_present_v140(r.row_id,r.report_id,r.part_count)))
 from stats
$$;

-- Verify actual reader contracts in the database, without downloading active detail.
create or replace function public.db_source_acceptance_v146(p_row_id bigint)
returns jsonb language plpgsql stable security invoker set search_path='' set statement_timeout='60s' as $$
declare p jsonb; m jsonb; mc jsonb; rid uuid; raw text; detail jsonb; browser jsonb; receipt record;
begin
 select performance_attribution into p from public.portfolio_db where id=p_row_id;
 if not found then return jsonb_build_object('status','SOURCE_MISSING'); end if;
 m:=p->'financial_econometrics'; mc:=p->'mc_optimizer_research';
 if m->>'detail_format' is distinct from 'CHUNKED_JSON_V1' or m->>'report_id' is null then
   return jsonb_build_object('status','SOURCE_MISSING'); end if;
 rid:=(m->>'report_id')::uuid;
 raw:=public.verify_econometrics_detail_v132(p_row_id,rid);
 if raw is null then return jsonb_build_object('status','SOURCE_INVALID'); end if;
 detail:=raw::jsonb;
 browser:=public.get_econometrics_detail_v132(p_row_id,rid);
 select r.report_id,r.manifest_sha256,r.detail_sha256,r.detail_bytes into receipt
 from attribution_detail_private.archive_receipts_v140 r where r.row_id=p_row_id and r.deleted_at is not null
 order by r.deleted_at desc,r.report_id limit 1;
 return jsonb_build_object('status','CHECKED',
  'source_seal_valid',exists(select 1 from attribution_detail_private.econometrics_seals_v135 s where s.row_id=p_row_id and s.report_id=rid and s.detail_sha256=m->>'detail_sha256' and s.part_count=(m->>'part_count')::integer and s.detail_bytes=(m->>'detail_bytes')::integer),
  'econ_research_boundary',detail->'research_only'='true'::jsonb and detail->'execution_permission'='false'::jsonb,
  'econ_panel_present',jsonb_typeof(detail->'panel'->'rows')='array',
  'browser_projection_valid',browser is not null and browser=jsonb_set(detail,'{panel}',(detail->'panel')-'rows') and not (browser->'panel' ? 'rows'),
  'mc_research_boundary',mc->'research_only'='true'::jsonb and mc->'execution_permission'='false'::jsonb and mc->'optimizer_permission'='false'::jsonb and mc->'trade_signal_enabled'='false'::jsonb,
  'mc_binding_present',jsonb_typeof(mc->'source_binding')='object' and (mc->'source_binding'->>'panel_sha256' ~ '^[a-f0-9]{64}$') and (mc->'source_binding'->>'input_sha256' ~ '^[a-f0-9]{64}$'),
  'agent_telemetry_present',exists(select 1 from public.agent_research_telemetry_v1861),
  'released_source_absent',case when receipt.report_id is not null then
   public.verify_econometrics_detail_v132(p_row_id,receipt.report_id) is null
   and public.get_econometrics_detail_v132(p_row_id,receipt.report_id) is null
   and not exists(select 1 from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id and c.report_id=receipt.report_id)
   and not exists(select 1 from attribution_detail_private.econometrics_seals_v135 s where s.row_id=p_row_id and s.report_id=receipt.report_id)
   else false end,
  'released_archive',case when receipt.report_id is not null then to_jsonb(receipt) else null end);
end; $$;

revoke all on function public.db_archive_candidates_v140(bigint) from public,anon,authenticated;
revoke all on function public.db_retention_policy_v145(bigint) from public,anon,authenticated;
revoke all on function public.db_source_acceptance_v146(bigint) from public,anon,authenticated;
grant execute on function public.db_archive_candidates_v140(bigint) to service_role;
grant execute on function public.db_retention_policy_v145(bigint) to service_role;
grant execute on function public.db_source_acceptance_v146(bigint) to service_role;
commit;
notify pgrst,'reload schema';

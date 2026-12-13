-- DB 1.4.6a: bounded API metadata audit; full byte and browser projection
-- verification remain in db_source_acceptance_v146, operator SQL only.
begin;
create or replace function public.db_source_metadata_v146a(p_row_id bigint)
returns jsonb language plpgsql stable security invoker set search_path='' set statement_timeout='8s' as $$
declare p jsonb; m jsonb; mc jsonb; rid uuid; receipt record; n bigint; lo integer; hi integer;
begin
 select performance_attribution into p from public.portfolio_db where id=p_row_id;
 if not found then return jsonb_build_object('status','SOURCE_MISSING'); end if;
 m:=p->'financial_econometrics'; mc:=p->'mc_optimizer_research';
 if m->>'storage' is distinct from 'SPLIT_V1' or m->>'detail_format' is distinct from 'CHUNKED_JSON_V1'
 or m->>'report_id' is null then return jsonb_build_object('status','SOURCE_MISSING'); end if;
 rid:=(m->>'report_id')::uuid;
 select count(*),min(part_no),max(part_no) into n,lo,hi from attribution_detail_private.econometrics_chunks
 where row_id=p_row_id and report_id=rid;
 select r.report_id,r.manifest_sha256,r.detail_sha256,r.detail_bytes into receipt
 from attribution_detail_private.archive_receipts_v140 r where r.row_id=p_row_id and r.deleted_at is not null
 order by r.deleted_at desc,r.report_id limit 1;
 return jsonb_build_object('status','METADATA_CHECKED','scope','METADATA_ONLY',
 'source_seal_valid',exists(select 1 from attribution_detail_private.econometrics_seals_v135 s
 where s.row_id=p_row_id and s.report_id=rid and s.detail_sha256=m->>'detail_sha256'
 and s.part_count=(m->>'part_count')::integer and s.detail_bytes=(m->>'detail_bytes')::integer
 and s.detail_version=m->>'version' and s.detail_status=m->>'status'),
 'source_chunk_coverage',n=(m->>'part_count')::integer and lo=0 and hi=n-1 and n between 1 and 128,
 'econ_manifest_boundary',m->'research_only'='true'::jsonb and m->'execution_permission'='false'::jsonb,
 'mc_research_boundary',mc->'research_only'='true'::jsonb and mc->'execution_permission'='false'::jsonb
 and mc->'optimizer_permission'='false'::jsonb and mc->'trade_signal_enabled'='false'::jsonb,
 'mc_binding_present',jsonb_typeof(mc->'source_binding')='object'
 and (mc->'source_binding'->>'panel_sha256' ~ '^[a-f0-9]{64}$')
 and (mc->'source_binding'->>'input_sha256' ~ '^[a-f0-9]{64}$'),
 'agent_telemetry_present',exists(select 1 from public.agent_research_telemetry_v1861),
 'released_source_absent',case when receipt.report_id is not null then receipt.report_id<>rid
 and not exists(select 1 from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id and c.report_id=receipt.report_id)
 and not exists(select 1 from attribution_detail_private.econometrics_seals_v135 s where s.row_id=p_row_id and s.report_id=receipt.report_id)
 else false end,
 'released_archive',case when receipt.report_id is not null then to_jsonb(receipt) else null end);
end; $$;
revoke all on function public.db_source_metadata_v146a(bigint) from public,anon,authenticated;
grant execute on function public.db_source_metadata_v146a(bigint) to service_role;
commit;
notify pgrst,'reload schema';

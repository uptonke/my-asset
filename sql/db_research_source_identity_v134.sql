-- DB 1.3.4: initial source + identity in ONE MVCC snapshot; subsequent identity only.
-- SHA256 over PostgreSQL JSONB text is a separate transport identity, not the
-- publisher's Python source_fingerprint or a replacement for raw chunk hashes.
begin;
create or replace function public.db_research_source_v134(
 p_row_id bigint,p_include_source boolean default false
) returns jsonb language plpgsql stable security invoker
 set search_path='' set statement_timeout='8s' as $$
declare src jsonb; p jsonb; m jsonb; ident jsonb;
begin
 if p_row_id is distinct from 1 or p_include_source is null then return null; end if;
 select jsonb_build_object(
   'ledger_data',ledger_data,'history_data',history_data,
   'attribution_benchmark_policy',attribution_benchmark_policy,
   'performance_attribution',performance_attribution)
 into src from public.portfolio_db where id=p_row_id;
 if not found then return null; end if;
 p:=src->'performance_attribution'; m:=p->'financial_econometrics';
 if jsonb_typeof(src->'ledger_data') is distinct from 'array'
 or jsonb_typeof(src->'history_data') is distinct from 'array'
 or jsonb_typeof(p) is distinct from 'object'
 or p->>'report_id' is null or p->>'report_id' is distinct from m->>'report_id'
 or m->>'storage' is distinct from 'SPLIT_V1'
 or m->>'detail_format' is distinct from 'CHUNKED_JSON_V1'
 or p->'execution_permission' is distinct from 'false'::jsonb
 or m->'research_only' is distinct from 'true'::jsonb
 or m->'execution_permission' is distinct from 'false'::jsonb
 or coalesce(m->>'detail_sha256','') !~ '^[a-f0-9]{64}$'
 or coalesce(p->'production_diagnostics'->>'source_fingerprint','') !~ '^[a-f0-9]{64}$'
 or p->>'engine_version' is null or p->>'generated_at' is null then return null; end if;
 ident:=jsonb_build_object(
   'report_id',p->>'report_id','engine_version',p->>'engine_version',
   'generated_at',p->>'generated_at',
   'source_fingerprint',p->'production_diagnostics'->>'source_fingerprint',
   'detail_sha256',m->>'detail_sha256',
   'source_sha256',encode(sha256(convert_to(src::text,'UTF8')),'hex'));
 return jsonb_build_object('version','DB_SOURCE_IDENTITY_V134','identity',ident)
   || case when p_include_source then jsonb_build_object('source',src) else '{}'::jsonb end;
end; $$;
revoke all on function public.db_research_source_v134(bigint,boolean) from public,anon,authenticated;
grant execute on function public.db_research_source_v134(bigint,boolean) to service_role;
commit;
notify pgrst,'reload schema';

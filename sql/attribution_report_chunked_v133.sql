-- Install after attribution_report_storage_v132.sql.
-- Existing inline/legacy split reports remain readable. No source rows rewritten.
begin;
create table if not exists attribution_detail_private.econometrics_chunks (
  row_id bigint not null references public.portfolio_db(id) on delete cascade,
  report_id uuid not null,
  part_no integer not null check(part_no between 0 and 127),
  body text not null check(octet_length(body) between 1 and 1000000),
  created_at timestamptz not null default clock_timestamp(),
  primary key(row_id,report_id,part_no)
);
alter table attribution_detail_private.econometrics_chunks enable row level security;
revoke all on attribution_detail_private.econometrics_chunks from public,anon,authenticated,service_role;
grant select on attribution_detail_private.econometrics_chunks to authenticated;
grant select,insert,delete on attribution_detail_private.econometrics_chunks to service_role;
drop policy if exists current_chunk_report on attribution_detail_private.econometrics_chunks;
create policy current_chunk_report on attribution_detail_private.econometrics_chunks for select to authenticated using (
  exists(select 1 from public.portfolio_db p where p.id=econometrics_chunks.row_id
    and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
    and p.performance_attribution->'financial_econometrics'->>'detail_format'='CHUNKED_JSON_V1'
    and p.performance_attribution->'financial_econometrics'->>'report_id'=econometrics_chunks.report_id::text)
);
drop policy if exists service_chunks on attribution_detail_private.econometrics_chunks;
create policy service_chunks on attribution_detail_private.econometrics_chunks for all to service_role using(true) with check(true);

-- Idempotent exact retry; immutable content and no authenticated writes.
create or replace function public.stage_econometrics_chunk_v133(
  p_row_id bigint,p_report_id uuid,p_part_no integer,p_body text,p_sha256 text
) returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare prior text;
begin
  if p_report_id is null or p_part_no is null or p_part_no not between 0 and 127
    or p_body is null or octet_length(p_body) not between 1 and 1000000
    or encode(sha256(convert_to(p_body,'UTF8')),'hex') is distinct from p_sha256 then
    raise exception 'Invalid chunk' using errcode='22023';
  end if;
  -- Serialize against finalize/cleanup for this portfolio. Lock acquired only
  -- for this short request, never across HTTP calls.
  perform 1 from public.portfolio_db where id=p_row_id for update;
  if not found then return false; end if;
  select body into prior from attribution_detail_private.econometrics_chunks
    where row_id=p_row_id and report_id=p_report_id and part_no=p_part_no;
  if found then return prior=p_body; end if;
  if exists(select 1 from public.portfolio_db p where p.id=p_row_id
      and p.performance_attribution->'financial_econometrics'->>'report_id'=p_report_id::text) then
    return false;
  end if;
  insert into attribution_detail_private.econometrics_chunks(row_id,report_id,part_no,body)
    values(p_row_id,p_report_id,p_part_no,p_body);
  return true;
end;
$$;

-- Exact text reconstruction; verify all indexes, byte count and full digest.
create or replace function attribution_detail_private.assemble_chunks_v133(
  p_row_id bigint,p_report_id uuid,p_count integer,p_bytes integer,p_sha256 text
) returns text language plpgsql stable security invoker set search_path='' as $$
declare assembled text; n integer; lo integer; hi integer;
begin
  if p_count is null or p_count not between 1 and 128 or p_bytes is null or p_bytes not between 1 and 64000000
    or p_sha256 is null or p_sha256 !~ '^[a-f0-9]{64}$' then return null; end if;
  select count(*)::integer,min(part_no),max(part_no),string_agg(body,'' order by part_no)
    into n,lo,hi,assembled
    from attribution_detail_private.econometrics_chunks where row_id=p_row_id and report_id=p_report_id;
  if n<>p_count or lo<>0 or hi<>p_count-1 or octet_length(assembled) is distinct from p_bytes
    or encode(sha256(convert_to(assembled,'UTF8')),'hex') is distinct from p_sha256 then return null; end if;
  return assembled;
end;
$$;

-- Publish only the compact parent after every staged byte is verified.
-- Same ledger/history/policy CAS plus previous generation CAS to avoid
-- replacing an intervening publisher's report. No big JSONB detail rewrite.
create or replace function public.finalize_econometrics_report_v133(
  p_row_id bigint,p_ledger jsonb,p_history jsonb,p_policy jsonb,p_previous_generated_at text,p_report jsonb
) returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare m jsonb; rid uuid; raw text; detail jsonb; changed integer;
begin
  perform 1 from public.portfolio_db p where p.id=p_row_id for update;
  if not found then return false; end if;
  m:=p_report->'financial_econometrics';
  if jsonb_typeof(p_report) is distinct from 'object' or jsonb_typeof(m) is distinct from 'object'
    or m->>'storage' is distinct from 'SPLIT_V1' or m->>'detail_format' is distinct from 'CHUNKED_JSON_V1'
    or m->'research_only' is distinct from 'true'::jsonb or m->'execution_permission' is distinct from 'false'::jsonb then
    raise exception 'Invalid report manifest' using errcode='22023';
  end if;
  rid:=(m->>'report_id')::uuid;
  raw:=attribution_detail_private.assemble_chunks_v133(p_row_id,rid,(m->>'part_count')::integer,(m->>'detail_bytes')::integer,m->>'detail_sha256');
  if raw is null then raise exception 'Incomplete or corrupt staged report' using errcode='22023'; end if;
  detail:=raw::jsonb;
  if jsonb_typeof(detail) is distinct from 'object'
    or m->>'version' is distinct from detail->>'version' or m->>'status' is distinct from detail->>'status'
    or detail->'research_only' is distinct from 'true'::jsonb
    or detail->'execution_permission' is distinct from 'false'::jsonb then
    raise exception 'Invalid research detail' using errcode='22023';
  end if;
  update public.portfolio_db p set performance_attribution=p_report
    where p.id=p_row_id and p.ledger_data::jsonb is not distinct from p_ledger
      and p.history_data::jsonb is not distinct from p_history
      and p.attribution_benchmark_policy is not distinct from p_policy
      and p.performance_attribution->>'generated_at' is not distinct from p_previous_generated_at;
  get diagnostics changed=row_count;
  return changed=1;
end;
$$;

-- Keep the v132 UI RPC contract, including legacy storage and parent RLS.
create or replace function public.get_econometrics_detail_v132(p_row_id bigint,p_report_id uuid)
returns jsonb language plpgsql stable security invoker set search_path='' set statement_timeout='60s' as $$
declare m jsonb; detail jsonb;
begin
  select p.performance_attribution->'financial_econometrics' into m from public.portfolio_db p
    where p.id=p_row_id and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
      and p.performance_attribution->'financial_econometrics'->>'report_id'=p_report_id::text;
  if not found then return null; end if;
  if m->>'detail_format'='CHUNKED_JSON_V1' then
    detail:=attribution_detail_private.assemble_chunks_v133(p_row_id,p_report_id,(m->>'part_count')::integer,(m->>'detail_bytes')::integer,m->>'detail_sha256')::jsonb;
  else
    select d.detail into detail from attribution_detail_private.econometrics_latest d
      where d.row_id=p_row_id and d.report_id=p_report_id;
  end if;
  if jsonb_typeof(detail->'panel')='object' then
    return jsonb_set(detail,'{panel}',(detail->'panel')-'rows');
  end if;
  return detail;
end;
$$;

-- Bounded per-chunk readback, only for the exact published current manifest.
create or replace function public.verify_econometrics_chunk_v133(p_row_id bigint,p_report_id uuid,p_part_no integer)
returns text language sql stable security invoker set search_path='' set statement_timeout='60s' as $$
  select c.body from attribution_detail_private.econometrics_chunks c
  join public.portfolio_db p on p.id=c.row_id
  where c.row_id=p_row_id and c.report_id=p_report_id and c.part_no=p_part_no
    and p.performance_attribution->'financial_econometrics'->>'detail_format'='CHUNKED_JSON_V1'
    and p.performance_attribution->'financial_econometrics'->>'report_id'=p_report_id::text;
$$;
-- Keep legacy service readback functional for both storage formats.
create or replace function public.verify_econometrics_detail_v132(p_row_id bigint,p_report_id uuid)
returns text language plpgsql stable security invoker set search_path='' set statement_timeout='60s' as $$
declare m jsonb; raw text;
begin
  select p.performance_attribution->'financial_econometrics' into m from public.portfolio_db p
    where p.id=p_row_id and p.performance_attribution->'financial_econometrics'->>'storage'='SPLIT_V1'
      and p.performance_attribution->'financial_econometrics'->>'report_id'=p_report_id::text;
  if not found then return null; end if;
  if m->>'detail_format'='CHUNKED_JSON_V1' then
    return attribution_detail_private.assemble_chunks_v133(p_row_id,p_report_id,(m->>'part_count')::integer,(m->>'detail_bytes')::integer,m->>'detail_sha256');
  end if;
  select d.detail::text into raw from attribution_detail_private.econometrics_latest d
    where d.row_id=p_row_id and d.report_id=p_report_id;
  return raw;
end;
$$;

-- Only expired inactive batches. Never delete current detail or source records.
create or replace function public.cleanup_econometrics_chunks_v133(p_row_id bigint)
returns integer language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare active_id text; n integer;
begin
  select p.performance_attribution->'financial_econometrics'->>'report_id' into active_id
    from public.portfolio_db p where p.id=p_row_id for update;
  if not found then return 0; end if;
  delete from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id
    and c.report_id::text is distinct from active_id and c.report_id in
    (select report_id from attribution_detail_private.econometrics_chunks where row_id=p_row_id
      group by report_id having max(created_at)<clock_timestamp()-interval '24 hours');
  get diagnostics n=row_count;
  return n;
end;
$$;
revoke all on function public.stage_econometrics_chunk_v133(bigint,uuid,integer,text,text) from public,anon,authenticated;
revoke all on function public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb) from public,anon,authenticated;
revoke all on function public.verify_econometrics_chunk_v133(bigint,uuid,integer) from public,anon,authenticated;
revoke all on function public.cleanup_econometrics_chunks_v133(bigint) from public,anon,authenticated;
revoke all on function attribution_detail_private.assemble_chunks_v133(bigint,uuid,integer,integer,text) from public,anon,authenticated;
revoke all on function public.get_econometrics_detail_v132(bigint,uuid) from public,anon,authenticated;
revoke all on function public.verify_econometrics_detail_v132(bigint,uuid) from public,anon,authenticated;
grant execute on function public.stage_econometrics_chunk_v133(bigint,uuid,integer,text,text) to service_role;
grant execute on function public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb) to service_role;
grant execute on function public.verify_econometrics_chunk_v133(bigint,uuid,integer) to service_role;
grant execute on function public.cleanup_econometrics_chunks_v133(bigint) to service_role;
grant execute on function attribution_detail_private.assemble_chunks_v133(bigint,uuid,integer,integer,text) to authenticated,service_role;
grant execute on function public.get_econometrics_detail_v132(bigint,uuid) to authenticated,service_role;
grant execute on function public.verify_econometrics_detail_v132(bigint,uuid) to service_role;
commit;
notify pgrst,'reload schema';
notify pgrst,'reload config';

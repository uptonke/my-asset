-- PUB 1.3.5. Install after v133. Preserve v133, RLS, CAS and readback.
begin;
create table if not exists attribution_detail_private.econometrics_seals_v135 (
 row_id bigint not null references public.portfolio_db(id) on delete cascade,
 report_id uuid not null,
 part_count integer not null check(part_count between 1 and 128),
 detail_bytes integer not null check(detail_bytes between 1 and 64000000),
 detail_sha256 text not null check(detail_sha256 ~ '^[a-f0-9]{64}$'),
 detail_version text not null,
 detail_status text not null,
 sealed_at timestamptz not null default clock_timestamp(),
 primary key(row_id,report_id)
);
alter table attribution_detail_private.econometrics_seals_v135 enable row level security;
revoke all on attribution_detail_private.econometrics_seals_v135 from public,anon,authenticated,service_role;
grant select,insert,delete on attribution_detail_private.econometrics_seals_v135 to service_role;
drop policy if exists service_seals_v135 on attribution_detail_private.econometrics_seals_v135;
create policy service_seals_v135 on attribution_detail_private.econometrics_seals_v135
 for all to service_role using(true) with check(true);

-- Expensive JSON parse in separate transaction. Same parent lock as staging and cleanup.
create or replace function public.seal_econometrics_report_v135(p_row_id bigint,p_manifest jsonb)
returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare rid uuid; raw text; detail jsonb; n integer; sz integer; sha text; v text; st text;
begin
 if jsonb_typeof(p_manifest) is distinct from 'object'
 or p_manifest->>'storage' is distinct from 'SPLIT_V1'
 or p_manifest->>'detail_format' is distinct from 'CHUNKED_JSON_V1'
 or p_manifest->'research_only' is distinct from 'true'::jsonb
 or p_manifest->'execution_permission' is distinct from 'false'::jsonb then
   raise exception 'Invalid report manifest' using errcode='22023';
 end if;
 rid:=(p_manifest->>'report_id')::uuid; n:=(p_manifest->>'part_count')::integer;
 sz:=(p_manifest->>'detail_bytes')::integer; sha:=p_manifest->>'detail_sha256';
 v:=p_manifest->>'version'; st:=p_manifest->>'status';
 perform 1 from public.portfolio_db where id=p_row_id for update;
 if not found then return false; end if;
 -- Exact repeat can be acknowledged; finalizer always rechecks the actual bytes.
 if exists(select 1 from attribution_detail_private.econometrics_seals_v135 s
  where s.row_id=p_row_id and s.report_id=rid and s.part_count=n and s.detail_bytes=sz
   and s.detail_sha256=sha and s.detail_version=v and s.detail_status=st) then return true; end if;
 raw:=attribution_detail_private.assemble_chunks_v133(p_row_id,rid,n,sz,sha);
 if raw is null then raise exception 'Incomplete or corrupt staged report' using errcode='22023'; end if;
 detail:=raw::jsonb;
 if jsonb_typeof(detail) is distinct from 'object'
 or v is null or st is null
 or v is distinct from detail->>'version' or st is distinct from detail->>'status'
 or detail->'research_only' is distinct from 'true'::jsonb
 or detail->'execution_permission' is distinct from 'false'::jsonb then
  raise exception 'Invalid research detail' using errcode='22023';
 end if;
 insert into attribution_detail_private.econometrics_seals_v135(row_id,report_id,part_count,detail_bytes,detail_sha256,detail_version,detail_status)
 values(p_row_id,rid,n,sz,sha,v,st);
 return true;
end; $$;

create or replace function public.finalize_econometrics_report_v135(
 p_row_id bigint,p_ledger jsonb,p_history jsonb,p_policy jsonb,p_previous_generated_at text,p_report jsonb
) returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare m jsonb; rid uuid; changed integer; prior jsonb;
begin
 select p.performance_attribution into prior from public.portfolio_db p where p.id=p_row_id for update;
 if not found then return false; end if;
 m:=p_report->'financial_econometrics';
 if jsonb_typeof(p_report) is distinct from 'object' or jsonb_typeof(m) is distinct from 'object'
 or m->>'storage' is distinct from 'SPLIT_V1' or m->>'detail_format' is distinct from 'CHUNKED_JSON_V1'
 or m->'research_only' is distinct from 'true'::jsonb or m->'execution_permission' is distinct from 'false'::jsonb then
  raise exception 'Invalid report manifest' using errcode='22023';
 end if;
 rid:=(m->>'report_id')::uuid;
 -- No stale publish, including after an ambiguous response.
 if not exists(select 1 from public.portfolio_db p where p.id=p_row_id
  and p.ledger_data::jsonb is not distinct from p_ledger
  and p.history_data::jsonb is not distinct from p_history
  and p.attribution_benchmark_policy is not distinct from p_policy
  and (p.performance_attribution->>'generated_at' is not distinct from p_previous_generated_at
       or p.performance_attribution is not distinct from p_report)) then return false; end if;
 if not exists(select 1 from attribution_detail_private.econometrics_seals_v135 s
   where s.row_id=p_row_id and s.report_id=rid and s.part_count=(m->>'part_count')::integer
   and s.detail_bytes=(m->>'detail_bytes')::integer and s.detail_sha256=m->>'detail_sha256'
   and s.detail_version=m->>'version' and s.detail_status=m->>'status') then
   raise exception 'Missing matching seal' using errcode='22023';
 end if;
 -- Recompute the exact full digest under the lock: never trust a stale seal
 -- after a chunk was removed/reinserted. Avoid repeating the full JSONB parse.
 if attribution_detail_private.assemble_chunks_v133(p_row_id,rid,(m->>'part_count')::integer,
       (m->>'detail_bytes')::integer,m->>'detail_sha256') is null then
   raise exception 'Incomplete or corrupt staged report' using errcode='22023';
 end if;
 if prior is not distinct from p_report then return true; end if;
 update public.portfolio_db p set performance_attribution=p_report
 where p.id=p_row_id and p.ledger_data::jsonb is not distinct from p_ledger
 and p.history_data::jsonb is not distinct from p_history
 and p.attribution_benchmark_policy is not distinct from p_policy
 and p.performance_attribution->>'generated_at' is not distinct from p_previous_generated_at;
 get diagnostics changed=row_count;
 return changed=1;
end; $$;

-- Same lock as staging/finalizing; never remove the active seal.
create or replace function public.cleanup_econometrics_seals_v135(p_row_id bigint)
returns integer language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare active_id text; n integer;
begin
 select performance_attribution->'financial_econometrics'->>'report_id' into active_id
 from public.portfolio_db where id=p_row_id for update;
 if not found then return 0; end if;
 delete from attribution_detail_private.econometrics_seals_v135 s where s.row_id=p_row_id
 and s.report_id::text is distinct from active_id and s.sealed_at<clock_timestamp()-interval '24 hours';
 get diagnostics n=row_count; return n;
end; $$;
revoke all on function public.seal_econometrics_report_v135(bigint,jsonb) from public,anon,authenticated;
revoke all on function public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb) from public,anon,authenticated;
revoke all on function public.cleanup_econometrics_seals_v135(bigint) from public,anon,authenticated;
grant execute on function public.seal_econometrics_report_v135(bigint,jsonb) to service_role;
grant execute on function public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb) to service_role;
grant execute on function public.cleanup_econometrics_seals_v135(bigint) to service_role;
commit;
notify pgrst,'reload schema';

-- DB 1.4 staged rollout. Install ONLY in an approved maintenance window:
-- legacy 24h deletion is suspended at cutover. No data is deleted by this file.
begin;
create table if not exists attribution_detail_private.archive_receipts_v140 (
 row_id bigint not null,
 report_id uuid not null,
 detail_sha256 text not null check(detail_sha256 ~ '^[a-f0-9]{64}$'),
 manifest_sha256 text not null check(manifest_sha256 ~ '^[a-f0-9]{64}$'),
 detail_bytes integer not null check(detail_bytes between 1 and 64000000),
 part_count integer not null check(part_count between 1 and 128),
 verified_at timestamptz not null default clock_timestamp(),
 deleted_at timestamptz,
 primary key(row_id,report_id)
);
alter table attribution_detail_private.archive_receipts_v140 enable row level security;
revoke all on attribution_detail_private.archive_receipts_v140 from public,anon,authenticated,service_role;
grant select,insert,update on attribution_detail_private.archive_receipts_v140 to service_role;
drop policy if exists service_archive_receipts_v140 on attribution_detail_private.archive_receipts_v140;
create policy service_archive_receipts_v140 on attribution_detail_private.archive_receipts_v140
 for all to service_role using(true) with check(true);

-- Metadata presence is NOT a cryptographic readback. The trusted worker must
-- independently download/verify bytes before registering a receipt.
create or replace function attribution_detail_private.archive_objects_present_v140(p_row_id bigint,p_report_id uuid,p_parts integer)
returns boolean language sql stable security invoker set search_path='' as $$
 select p_parts between 1 and 128
 and exists(select 1 from storage.buckets b where b.id='econometrics-private-archive' and b.public=false)
 and not exists(
  select 1 from (
    select 'v1/'||p_row_id||'/'||p_report_id||'/manifest.json' as name
    union all
    select 'v1/'||p_row_id||'/'||p_report_id||'/'||lpad(i::text,3,'0')||'.gz'
    from generate_series(0,p_parts-1) as i
  ) expected
  where not exists(select 1 from storage.objects o
    where o.bucket_id='econometrics-private-archive' and o.name=expected.name
    and case when o.metadata->>'size' ~ '^[0-9]+$' then (o.metadata->>'size')::numeric between 1 and 1004096 else false end)
 )
$$;

create or replace function public.db_archive_health_v140()
returns jsonb language sql stable security invoker set search_path='' as $$
 select jsonb_build_object(
 'database_bytes',pg_database_size(current_database()),
 'chunk_relation_bytes',pg_total_relation_size('attribution_detail_private.econometrics_chunks'::regclass),
 'storage_bytes',coalesce(sum(case when metadata->>'size' ~ '^[0-9]+$' then (metadata->>'size')::numeric else 0 end),0),
 'archive_bytes',coalesce(sum(case when bucket_id='econometrics-private-archive' and metadata->>'size' ~ '^[0-9]+$' then (metadata->>'size')::numeric else 0 end),0),
 'unknown_size_objects',count(*) filter(where (metadata->>'size' ~ '^[0-9]+$') is not true),
 'private_bucket',exists(select 1 from storage.buckets where id='econometrics-private-archive' and public=false),
 'registered_reports',(select count(*) from attribution_detail_private.archive_receipts_v140),
 'released_reports',(select count(*) from attribution_detail_private.archive_receipts_v140 where deleted_at is not null))
 from storage.objects
$$;

-- Oldest intact-looking sealed candidate first; never export unsealed batches.
-- Actual byte/hash validation is mandatory in the worker.
create or replace function public.db_archive_candidates_v140(p_row_id bigint)
returns jsonb language sql stable security invoker set search_path='' as $$
 with batches as (
  select c.report_id,count(*) n,sum(octet_length(c.body)) bytes,min(c.part_no) lo,max(c.part_no) hi
  from attribution_detail_private.econometrics_chunks c where c.row_id=p_row_id group by c.report_id
 ), candidates as (
  select s.report_id,s.detail_bytes,s.part_count,s.detail_sha256,s.sealed_at,
   attribution_detail_private.archive_objects_present_v140(s.row_id,s.report_id,s.part_count) as has_archive
  from attribution_detail_private.econometrics_seals_v135 s join batches b using(report_id)
  join public.portfolio_db p on p.id=s.row_id
  left join attribution_detail_private.archive_receipts_v140 r on r.row_id=s.row_id and r.report_id=s.report_id
  where s.row_id=p_row_id and b.n=s.part_count and b.bytes=s.detail_bytes and b.lo=0 and b.hi=s.part_count-1
   and p.performance_attribution->'financial_econometrics'->>'report_id' is not null
   and r.report_id is null
  order by s.sealed_at,s.report_id limit 1
 )
 select coalesce(jsonb_agg(to_jsonb(candidates)),'[]'::jsonb) from candidates
$$;

create or replace function public.db_register_archive_v140(p_row_id bigint,p_report_id uuid,p_detail_sha256 text,p_manifest_sha256 text)
returns boolean language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare s attribution_detail_private.econometrics_seals_v135%rowtype;
begin
 perform 1 from public.portfolio_db where id=p_row_id for update;
 if not found then return false; end if;
 select * into s from attribution_detail_private.econometrics_seals_v135 where row_id=p_row_id and report_id=p_report_id;
 if not found or s.detail_sha256 is distinct from p_detail_sha256
  or (p_manifest_sha256 ~ '^[a-f0-9]{64}$') is not true then return false; end if;
 if not attribution_detail_private.archive_objects_present_v140(p_row_id,p_report_id,s.part_count)
  or attribution_detail_private.assemble_chunks_v133(p_row_id,p_report_id,s.part_count,s.detail_bytes,s.detail_sha256) is null then return false; end if;
 insert into attribution_detail_private.archive_receipts_v140(row_id,report_id,detail_sha256,manifest_sha256,detail_bytes,part_count)
 values(p_row_id,p_report_id,s.detail_sha256,p_manifest_sha256,s.detail_bytes,s.part_count)
 on conflict(row_id,report_id) do update set verified_at=clock_timestamp()
 where archive_receipts_v140.detail_sha256=excluded.detail_sha256
 and archive_receipts_v140.manifest_sha256=excluded.manifest_sha256
 and archive_receipts_v140.detail_bytes=excluded.detail_bytes
 and archive_receipts_v140.part_count=excluded.part_count and archive_receipts_v140.deleted_at is null;
 return found;
end; $$;

-- Explicit operator-only release of ONE reviewed inactive report. No caller in
-- scheduled workflow. Trusted worker must reverify archive and register first.
-- Never authorize release based on object count or receipt alone.
create or replace function public.db_release_archive_v140(p_row_id bigint,p_report_id uuid,p_manifest_sha256 text,p_dependency_reviewed boolean default false)
returns integer language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare active_id text; s attribution_detail_private.econometrics_seals_v135%rowtype;
 r attribution_detail_private.archive_receipts_v140%rowtype; n integer;
begin
 if p_dependency_reviewed is distinct from true then return 0; end if;
 select performance_attribution->'financial_econometrics'->>'report_id' into active_id
 from public.portfolio_db where id=p_row_id for update;
 if not found or active_id is null or active_id=p_report_id::text then return 0; end if;
 select * into s from attribution_detail_private.econometrics_seals_v135 where row_id=p_row_id and report_id=p_report_id;
 if not found or s.sealed_at>=clock_timestamp()-interval '24 hours' then return 0; end if;
 select * into r from attribution_detail_private.archive_receipts_v140 where row_id=p_row_id and report_id=p_report_id for update;
 if not found or r.deleted_at is not null or r.verified_at<clock_timestamp()-interval '15 minutes'
 or r.manifest_sha256 is distinct from p_manifest_sha256 or r.detail_sha256 is distinct from s.detail_sha256
 or r.detail_bytes<>s.detail_bytes or r.part_count<>s.part_count then return 0; end if;
 if exists(select 1 from attribution_detail_private.econometrics_chunks where row_id=p_row_id and report_id=p_report_id
  and created_at>=clock_timestamp()-interval '24 hours') then return 0; end if;
 if not attribution_detail_private.archive_objects_present_v140(p_row_id,p_report_id,s.part_count)
 or attribution_detail_private.assemble_chunks_v133(p_row_id,p_report_id,s.part_count,s.detail_bytes,s.detail_sha256) is null then return 0; end if;
 delete from attribution_detail_private.econometrics_chunks where row_id=p_row_id and report_id=p_report_id;
 get diagnostics n=row_count;
 if n<>s.part_count then raise exception 'Archive release count mismatch'; end if;
 delete from attribution_detail_private.econometrics_seals_v135 where row_id=p_row_id and report_id=p_report_id;
 update attribution_detail_private.archive_receipts_v140 set deleted_at=clock_timestamp()
 where row_id=p_row_id and report_id=p_report_id;
 return n;
end; $$;

-- Cutover: prevent old publishers from deleting unarchived data.
-- Deliberately no-op, including unsealed fragments. Capacity must be monitored.
create or replace function public.cleanup_econometrics_chunks_v133(p_row_id bigint)
returns integer language sql security invoker set search_path='' set statement_timeout='60s' as $$ select 0 $$;
create or replace function public.cleanup_econometrics_seals_v135(p_row_id bigint)
returns integer language sql security invoker set search_path='' set statement_timeout='60s' as $$ select 0 $$;

revoke all on function attribution_detail_private.archive_objects_present_v140(bigint,uuid,integer) from public,anon,authenticated;
revoke all on function public.db_archive_health_v140() from public,anon,authenticated;
revoke all on function public.db_archive_candidates_v140(bigint) from public,anon,authenticated;
revoke all on function public.db_register_archive_v140(bigint,uuid,text,text) from public,anon,authenticated;
revoke all on function public.db_release_archive_v140(bigint,uuid,text,boolean) from public,anon,authenticated;
revoke all on function public.cleanup_econometrics_chunks_v133(bigint) from public,anon,authenticated;
revoke all on function public.cleanup_econometrics_seals_v135(bigint) from public,anon,authenticated;
grant execute on function attribution_detail_private.archive_objects_present_v140(bigint,uuid,integer) to service_role;
grant execute on function public.db_archive_health_v140() to service_role;
grant execute on function public.db_archive_candidates_v140(bigint) to service_role;
grant execute on function public.db_register_archive_v140(bigint,uuid,text,text) to service_role;
grant execute on function public.db_release_archive_v140(bigint,uuid,text,boolean) to service_role;
grant execute on function public.cleanup_econometrics_chunks_v133(bigint) to service_role;
grant execute on function public.cleanup_econometrics_seals_v135(bigint) to service_role;
commit;
notify pgrst,'reload schema';

-- Optional private, compact research-monitor archive. No modification of existing archives.
-- Requires the reviewed PRICE v105 singleton owner binding and existing v174/v1745.
begin;
do $$ begin
 if (select count(*) from public.price_reader_owner_v105)<>1 then
   raise exception 'ECON_DASHBOARD_OWNER_REVIEW_REQUIRED';
 end if;
end $$;
create table if not exists public.econ_dashboard_v1711 (
 report_id uuid primary key,
 recorded_at timestamptz not null default clock_timestamp(),
 summary_sha256 text not null check(summary_sha256 ~ '^[a-f0-9]{64}$'),
 summary text not null check(octet_length(summary) between 1 and 32768),
 archive_status text not null check(archive_status in ('ARCHIVED','ARCHIVE_BLOCKED','ARCHIVE_UNCONFIRMED','NOT_ENABLED','NOT_ARCHIVED')),
 capacity jsonb not null,
 bytes integer generated always as (octet_length(summary)+octet_length(capacity::text)) stored,
 check(encode(sha256(convert_to(summary,'UTF8')),'hex')=summary_sha256)
);
alter table public.econ_dashboard_v1711 enable row level security;
revoke all on public.econ_dashboard_v1711 from public,anon,authenticated,service_role;
grant select on public.econ_dashboard_v1711 to authenticated,service_role;
drop policy if exists econ_dashboard_owner_v1711 on public.econ_dashboard_v1711;
create policy econ_dashboard_owner_v1711 on public.econ_dashboard_v1711 for select to authenticated
 using (exists(select 1 from public.price_reader_owner_v105 o where o.id=1 and o.owner_uid=(select auth.uid())));

create or replace function public.archive_econ_dashboard_v1711(
 p_report_id uuid,p_summary text,p_sha256 text,p_archive_status text,p_index_saved_bytes integer
) returns jsonb language plpgsql security definer set search_path='' as $$
declare p jsonb; existing public.econ_dashboard_v1711%rowtype; r public.econ_research_receipts_v1745%rowtype;
 blocks_bytes bigint; receipt_bytes bigint; legacy_bytes bigint; n bigint; monitor_bytes bigint;
 new_bytes bigint; cap jsonb; st text; now_at timestamptz;
begin
 if p_report_id is null or p_summary is null or octet_length(p_summary) not between 1 and 32768
 or p_sha256 is null or encode(sha256(convert_to(p_summary,'UTF8')),'hex') is distinct from p_sha256
 or p_index_saved_bytes is null or p_index_saved_bytes not between 0 and 4000000
 or p_archive_status is null or p_archive_status not in ('ARCHIVED','ALREADY_ARCHIVED','ARCHIVE_BLOCKED','ARCHIVE_UNCONFIRMED','NOT_ENABLED')
 then raise exception 'INVALID_DASHBOARD';end if;
 p:=p_summary::jsonb;
 if p->>'version' is distinct from 'ECON_DASHBOARD_V1711'
 or p->>'status' is distinct from 'RESEARCH_ONLY' or p->>'report_id' is distinct from p_report_id::text
 or coalesce(p->>'commit','') !~ '^[a-f0-9]{40}$'
 or coalesce(p->>'source_sections_sha256','') !~ '^[a-f0-9]{64}$'
 or p->'research_only' is distinct from 'true'::jsonb
 or p->'execution_permission' is distinct from 'false'::jsonb
 or p->'ranking_permission' is distinct from 'false'::jsonb
 or p->'model_promotion_permission' is distinct from 'false'::jsonb
 or p->'pit_permission' is distinct from 'false'::jsonb
 or p->'inference_permission' is distinct from 'false'::jsonb
 or p->'historical_search_complete' is distinct from 'false'::jsonb
 or p->>'holdout_status' is distinct from 'CONTAMINATED_HOLDOUT'
 or p->'formal' is distinct from jsonb_build_object('dsr','BLOCKED_INCOMPLETE_TRIAL_REGISTRY',
     'pbo','BLOCKED_NO_ADMITTED_TRIAL_FAMILY','rc','BLOCKED_NO_ADMITTED_TRIAL_FAMILY','spa','BLOCKED_NO_ADMITTED_TRIAL_FAMILY')
 or jsonb_typeof(p->'registry') is distinct from 'object'
 or p->'registry'->'independent_trial_count' is distinct from 'null'::jsonb
 or jsonb_typeof(p->'forward') is distinct from 'object'
 or jsonb_typeof(p->'robustness') is distinct from 'object'
 or jsonb_typeof(p->'placebo') is distinct from 'object'
 or jsonb_typeof(p->'calendar') is distinct from 'object'
 then raise exception 'INVALID_DASHBOARD_CONTRACT';end if;
 -- Do not allow a caller to attach a projection to a different live report.
 if not exists(select 1 from public.portfolio_db b where b.id=1
      and b.performance_attribution->>'report_id'=p_report_id::text
      and b.performance_attribution->>'commit_sha'=p->>'commit'
      and b.performance_attribution->'financial_econometrics'->>'report_id'=p_report_id::text
      and b.performance_attribution->'financial_econometrics'->>'status'='RESEARCH_ONLY')
 then raise exception 'DASHBOARD_REPORT_MISMATCH';end if;
 -- Shared full-archive lock gives a consistent capacity witness.
 perform pg_advisory_xact_lock(1740001);
 select * into existing from public.econ_dashboard_v1711 where report_id=p_report_id;
 if found then
   if existing.summary_sha256 is distinct from p_sha256 then raise exception 'DASHBOARD_RECEIPT_CONFLICT';end if;
   return jsonb_build_object('status','ALREADY_ARCHIVED','report_id',p_report_id,'summary_sha256',existing.summary_sha256);
 end if;
 now_at:=clock_timestamp();
 select * into r from public.econ_research_receipts_v1745 where report_id=p_report_id;
 if found then
   if r.manifest::jsonb->>'commit' is distinct from p->>'commit' then raise exception 'DASHBOARD_ARCHIVE_MISMATCH';end if;
   -- Count only blocks not referenced by an earlier full receipt.
   select coalesce(sum(b.bytes),0) into new_bytes
   from public.econ_research_blocks_v1745 b
   where b.sha256 in(select value from jsonb_each_text(r.manifest::jsonb->'refs'))
     and not exists(select 1 from public.econ_research_receipts_v1745 old
       where (old.recorded_at,old.report_id)<(r.recorded_at,r.report_id)
         and exists(select 1 from jsonb_each_text(old.manifest::jsonb->'refs') x where x.value=b.sha256));
   new_bytes:=new_bytes+r.bytes;
   st:='ARCHIVED';
 else
   if p_archive_status in ('ARCHIVED','ALREADY_ARCHIVED') then raise exception 'DASHBOARD_ARCHIVE_MISMATCH';end if;
   new_bytes:=null;st:=p_archive_status;
 end if;
 select coalesce(sum(bytes),0),count(*) into blocks_bytes,n from public.econ_research_blocks_v1745;
 select coalesce(sum(bytes),0) into receipt_bytes from public.econ_research_receipts_v1745;
 select coalesce(sum(octet_length(payload)),0) into legacy_bytes from public.econometrics_research_governance_v174;
 select coalesce(sum(bytes),0) into monitor_bytes from public.econ_dashboard_v1711;
 cap:=jsonb_build_object('full_limit_bytes',64000000,'full_used_bytes',blocks_bytes+receipt_bytes+legacy_bytes,
   'block_bytes',blocks_bytes,'receipt_bytes',receipt_bytes,'legacy_bytes',legacy_bytes,'unique_blocks',n,
   'full_receipts',(select count(*) from public.econ_research_receipts_v1745),
   'latest_full_new_bytes',new_bytes,'index_encoded_saved_bytes',p_index_saved_bytes,
   'monitor_limit_bytes',8000000,'monitor_used_before_bytes',monitor_bytes,
   'monitor_receipts_before',(select count(*) from public.econ_dashboard_v1711));
 if monitor_bytes+octet_length(p_summary)+octet_length(cap::text)>8000000 then raise exception 'DASHBOARD_BUDGET';end if;
 insert into public.econ_dashboard_v1711(report_id,recorded_at,summary_sha256,summary,archive_status,capacity)
 values(p_report_id,now_at,p_sha256,p_summary,st,cap);
 return jsonb_build_object('status','ARCHIVED','report_id',p_report_id,'summary_sha256',p_sha256);
end $$;
revoke all on function public.archive_econ_dashboard_v1711(uuid,text,text,text,integer) from public,anon,authenticated,service_role;
grant execute on function public.archive_econ_dashboard_v1711(uuid,text,text,text,integer) to service_role;

-- SECURITY INVOKER: owner RLS applies, no raw archive access; exact summary bytes for browser hash.
create or replace function public.get_econ_dashboard_v1711()
returns jsonb language sql stable security invoker set search_path='' set statement_timeout='10s' as $$
 select jsonb_build_object('report_id',d.report_id,'recorded_at',d.recorded_at,
   'summary_sha256',d.summary_sha256,'summary_text',d.summary,
   'archive_status',d.archive_status,'capacity',d.capacity,'receipt_bytes',d.bytes)
 from public.econ_dashboard_v1711 d order by d.recorded_at desc,d.report_id desc limit 1
$$;
revoke all on function public.get_econ_dashboard_v1711() from public,anon,authenticated,service_role;
grant execute on function public.get_econ_dashboard_v1711() to authenticated,service_role;
commit;
notify pgrst,'reload schema';

-- Optional, reviewed service-only append archive; no portfolio mutations.
begin;
create table if not exists public.econometrics_research_governance_v174 (
 report_id uuid primary key,
 commit_sha text not null check(commit_sha ~ '^[a-f0-9]{40}$'),
 recorded_at timestamptz not null default clock_timestamp(),
 payload_sha256 text not null check(payload_sha256 ~ '^[a-f0-9]{64}$'),
 payload text not null check(octet_length(payload) between 1 and 4000000),
 check(encode(sha256(convert_to(payload,'UTF8')),'hex')=payload_sha256)
);
alter table public.econometrics_research_governance_v174 enable row level security;
revoke all on public.econometrics_research_governance_v174 from public,anon,authenticated,service_role;
grant select on public.econometrics_research_governance_v174 to service_role;
grant insert(report_id,commit_sha,payload_sha256,payload) on public.econometrics_research_governance_v174 to service_role;
create or replace function public.archive_econ_research_v174(p_report_id uuid,p_commit text,p_sha256 text,p_payload text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare old_sha text; p jsonb; bytes bigint;
begin
 if p_report_id is null or p_commit is null or p_commit !~ '^[a-f0-9]{40}$'
 or p_payload is null or octet_length(p_payload) not between 1 and 4000000
 or p_sha256 is null or encode(sha256(convert_to(p_payload,'UTF8')),'hex') is distinct from p_sha256
 then raise exception 'INVALID_RESEARCH_PAYLOAD'; end if;
 p:=p_payload::jsonb;
 if p->>'version' is distinct from 'ECON_1.7.0-1.7.4'
 or p->>'report_id' is distinct from p_report_id::text or p->>'commit' is distinct from p_commit
 or p->'research_only' is distinct from 'true'::jsonb
 or p->'execution_permission' is distinct from 'false'::jsonb
 or p->'ranking_permission' is distinct from 'false'::jsonb
 or p->'model_promotion_permission' is distinct from 'false'::jsonb
 or p->'pit_permission' is distinct from 'false'::jsonb
 or p->'holdout_audit'->'untouched_holdout_certified' is distinct from 'false'::jsonb
 or p->'trial_registry'->>'coverage' is distinct from 'OBSERVED_SOURCE_FAMILIES_ONLY_NOT_ALL_HISTORICAL_SEARCH'
 then raise exception 'INVALID_RESEARCH_CONTRACT'; end if;
 perform pg_advisory_xact_lock(1740001);
 select payload_sha256 into old_sha from public.econometrics_research_governance_v174 where report_id=p_report_id;
 if found then
   if old_sha is distinct from p_sha256 then raise exception 'RESEARCH_RECEIPT_CONFLICT'; end if;
   return jsonb_build_object('status','ALREADY_ARCHIVED','report_id',p_report_id,'payload_sha256',old_sha);
 end if;
 -- Logical UTF-8 payload budget, not a disk-size prediction. Stop, never prune silently.
 select coalesce(sum(octet_length(payload)),0) into bytes from public.econometrics_research_governance_v174;
 if bytes+octet_length(p_payload)>64000000 then raise exception 'RESEARCH_ARCHIVE_BUDGET'; end if;
 insert into public.econometrics_research_governance_v174(report_id,commit_sha,payload_sha256,payload)
 values(p_report_id,p_commit,p_sha256,p_payload);
 return jsonb_build_object('status','ARCHIVED','report_id',p_report_id,'payload_sha256',p_sha256);
end;
$$;
revoke all on function public.archive_econ_research_v174(uuid,text,text,text) from public,anon,authenticated,service_role;
grant execute on function public.archive_econ_research_v174(uuid,text,text,text) to service_role;
commit;
notify pgrst,'reload schema';

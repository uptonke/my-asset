-- Optional replacement archive; preserves v174 data. Service-only, no portfolio writes.
begin;
create table if not exists public.econ_research_blocks_v1745 (
 sha256 text primary key check(sha256 ~ '^[a-f0-9]{64}$'),
 encoded text not null check(octet_length(encoded) between 1 and 4000000),
 bytes integer generated always as (octet_length(encoded)) stored,
 check(encode(sha256(convert_to(encoded,'UTF8')),'hex')=sha256)
);
create table if not exists public.econ_research_receipts_v1745 (
 report_id uuid primary key,
 recorded_at timestamptz not null default clock_timestamp(),
 manifest_sha256 text not null check(manifest_sha256 ~ '^[a-f0-9]{64}$'),
 manifest text not null check(octet_length(manifest) between 1 and 65536),
 bytes integer generated always as (octet_length(manifest)) stored,
 check(encode(sha256(convert_to(manifest,'UTF8')),'hex')=manifest_sha256)
);
alter table public.econ_research_blocks_v1745 enable row level security;
alter table public.econ_research_receipts_v1745 enable row level security;
revoke all on public.econ_research_blocks_v1745,public.econ_research_receipts_v1745 from public,anon,authenticated,service_role;
grant select on public.econ_research_blocks_v1745,public.econ_research_receipts_v1745 to service_role;
-- Service worker is trusted; no direct insert privileges. Definer has empty search_path,
-- fixed relations, no dynamic SQL, and EXECUTE limited to the service role.
create or replace function public.archive_econ_research_v1745(p_report_id uuid,p_manifest text,p_sha256 text,p_blocks jsonb)
returns jsonb language plpgsql security definer set search_path='' as $$
declare p jsonb; old_sha text; stored bigint; new_bytes bigint; n integer;
begin
 if p_report_id is null or p_manifest is null or octet_length(p_manifest) not between 1 and 65536
 or p_sha256 is null or encode(sha256(convert_to(p_manifest,'UTF8')),'hex') is distinct from p_sha256
 or jsonb_typeof(p_blocks) is distinct from 'object' then raise exception 'INVALID_ARCHIVE'; end if;
 p:=p_manifest::jsonb;
 if p->>'version' is distinct from 'ECON_1.7.4.1-1.7.4.5'
 or p->>'report_id' is distinct from p_report_id::text or coalesce(p->>'commit','') !~ '^[a-f0-9]{40}$'
 or p->>'codec' is distinct from 'CANONICAL_JSON_ZLIB_BASE64_V1'
 or p->'research_only' is distinct from 'true'::jsonb
 or p->'execution_permission' is distinct from 'false'::jsonb
 or p->'ranking_permission' is distinct from 'false'::jsonb
 or p->'model_promotion_permission' is distinct from 'false'::jsonb
 or p->'pit_permission' is distinct from 'false'::jsonb
 or p->'inference_permission' is distinct from 'false'::jsonb
 or p->>'holdout_status' is distinct from 'CONTAMINATED_HOLDOUT'
 or jsonb_typeof(p->'refs') is distinct from 'object' then raise exception 'INVALID_MANIFEST'; end if;
 select count(*) into n from jsonb_each_text(p->'refs');
 if n not between 1 and 512
 or exists(select 1 from jsonb_each_text(p->'refs') r where r.value is null or r.value !~ '^[a-f0-9]{64})
 or exists(select 1 from jsonb_each_text(p_blocks) b where b.key !~ '^[a-f0-9]{64}$' or b.value is null
    or octet_length(b.value) not between 1 and 4000000
    or encode(sha256(convert_to(b.value,'UTF8')),'hex')<>b.key
    or not exists(select 1 from jsonb_each_text(p->'refs') r where r.value=b.key))
 then raise exception 'INVALID_BLOCKS'; end if;
 if (select coalesce(sum(octet_length(value)),0) from jsonb_each_text(p_blocks))>4000000 then raise exception 'WIRE_LIMIT'; end if;
 perform pg_advisory_xact_lock(1740001);
 select manifest_sha256 into old_sha from public.econ_research_receipts_v1745 where report_id=p_report_id;
 if found then
   if old_sha is distinct from p_sha256 then raise exception 'RECEIPT_CONFLICT'; end if;
   return jsonb_build_object('status','ALREADY_ARCHIVED','report_id',p_report_id,'manifest_sha256',old_sha);
 end if;
 select coalesce(sum(bytes),0) into stored from public.econ_research_blocks_v1745;
 stored:=stored+(select coalesce(sum(bytes),0) from public.econ_research_receipts_v1745)
              +(select coalesce(sum(octet_length(payload)),0) from public.econometrics_research_governance_v174);
 select coalesce(sum(octet_length(b.value)),0) into new_bytes from jsonb_each_text(p_blocks) b
 where not exists(select 1 from public.econ_research_blocks_v1745 x where x.sha256=b.key);
 if stored+new_bytes+octet_length(p_manifest)>64000000 then raise exception 'ARCHIVE_BUDGET'; end if;
 insert into public.econ_research_blocks_v1745(sha256,encoded)
 select key,value from jsonb_each_text(p_blocks) on conflict(sha256) do nothing;
 insert into public.econ_research_receipts_v1745(report_id,manifest_sha256,manifest)
 values(p_report_id,p_sha256,p_manifest);
 return jsonb_build_object('status','ARCHIVED','report_id',p_report_id,'manifest_sha256',p_sha256,'new_block_bytes',new_bytes);
end;
$$;
revoke all on function public.archive_econ_research_v1745(uuid,text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.archive_econ_research_v1745(uuid,text,text,jsonb) to service_role;
commit;
notify pgrst,'reload schema';
 or not (p_blocks ? r.value))
 or exists(select 1 from jsonb_each_text(p_blocks) b where b.key !~ '^[a-f0-9]{64}$' or b.value is null
    or octet_length(b.value) not between 1 and 4000000
    or encode(sha256(convert_to(b.value,'UTF8')),'hex')<>b.key
    or not exists(select 1 from jsonb_each_text(p->'refs') r where r.value=b.key))
 then raise exception 'INVALID_BLOCKS'; end if;
 if (select coalesce(sum(octet_length(value)),0) from jsonb_each_text(p_blocks))>4000000 then raise exception 'WIRE_LIMIT'; end if;
 perform pg_advisory_xact_lock(1740001);
 select manifest_sha256 into old_sha from public.econ_research_receipts_v1745 where report_id=p_report_id;
 if found then
   if old_sha is distinct from p_sha256 then raise exception 'RECEIPT_CONFLICT'; end if;
   return jsonb_build_object('status','ALREADY_ARCHIVED','report_id',p_report_id,'manifest_sha256',old_sha);
 end if;
 select coalesce(sum(bytes),0) into stored from public.econ_research_blocks_v1745;
 stored:=stored+(select coalesce(sum(bytes),0) from public.econ_research_receipts_v1745)
              +(select coalesce(sum(octet_length(payload)),0) from public.econometrics_research_governance_v174);
 select coalesce(sum(octet_length(b.value)),0) into new_bytes from jsonb_each_text(p_blocks) b
 where not exists(select 1 from public.econ_research_blocks_v1745 x where x.sha256=b.key);
 if stored+new_bytes+octet_length(p_manifest)>64000000 then raise exception 'ARCHIVE_BUDGET'; end if;
 insert into public.econ_research_blocks_v1745(sha256,encoded)
 select key,value from jsonb_each_text(p_blocks) on conflict(sha256) do nothing;
 insert into public.econ_research_receipts_v1745(report_id,manifest_sha256,manifest)
 values(p_report_id,p_sha256,p_manifest);
 return jsonb_build_object('status','ARCHIVED','report_id',p_report_id,'manifest_sha256',p_sha256,'new_block_bytes',new_bytes);
end;
$$;
revoke all on function public.archive_econ_research_v1745(uuid,text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.archive_econ_research_v1745(uuid,text,text,jsonb) to service_role;
commit;
notify pgrst,'reload schema';

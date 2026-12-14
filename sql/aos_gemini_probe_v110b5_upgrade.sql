-- PROPOSED manual upgrade on a verified EMPTY v110b slot only.
-- No provider call, seed, reset, or production authorization.
begin;
set local createrole_self_grant='';
lock table public.aos_gemini_probe_v110b in access exclusive mode;
do $$ begin
 if exists(select 1 from public.aos_gemini_probe_v110b) then raise exception 'AOS upgrade requires empty slot'; end if;
 -- Usage is not authority to grant usage. Refuse before creating roles or objects.
 if not pg_catalog.has_schema_privilege(current_user,'public','USAGE WITH GRANT OPTION')
 then raise exception 'AOS public schema USAGE grant option required' using errcode='42501'; end if;
end $$;
alter table public.aos_gemini_probe_v110b add column review_permit_sha256 text not null
 check(review_permit_sha256 ~ '^[0-9a-f]{64}$' and review_permit_sha256<>repeat('0',64));
alter table public.aos_gemini_probe_v110b add column execution_db_sha256 text not null
 check(execution_db_sha256 ~ '^[0-9a-f]{64}$' and execution_db_sha256<>repeat('0',64));
create role aos_probe_executor_v110b5 nologin noinherit nosuperuser nocreatedb nocreaterole noreplication nobypassrls;
-- Restricted CREATEROLE migrator must temporarily have SET, not INHERIT.
do $$ begin
 if not (select rolsuper from pg_catalog.pg_roles where rolname=current_user) then
  execute pg_catalog.format('GRANT aos_probe_executor_v110b5 TO %I WITH SET TRUE, INHERIT FALSE GRANTED BY CURRENT_USER',current_user);
  if not pg_has_role(current_user,'aos_probe_executor_v110b5','SET') then raise exception 'AOS executor SET preflight failed'; end if;
 end if;
end $$;
create schema aos_probe_private_v110b5;
revoke all on schema aos_probe_private_v110b5 from public,anon,authenticated,service_role;
grant usage,create on schema aos_probe_private_v110b5 to aos_probe_executor_v110b5;
grant usage on schema aos_probe_private_v110b5 to service_role;
grant usage on schema public to aos_probe_executor_v110b5;
revoke update(state,claimed_at,recorded_at,receipt) on public.aos_gemini_probe_v110b from service_role;
grant select on public.aos_gemini_probe_v110b to aos_probe_executor_v110b5;
grant update(state,claimed_at,recorded_at,receipt) on public.aos_gemini_probe_v110b to aos_probe_executor_v110b5;
create policy aos_b5_executor_select on public.aos_gemini_probe_v110b for select to aos_probe_executor_v110b5 using(true);
create policy aos_b5_executor_update on public.aos_gemini_probe_v110b for update to aos_probe_executor_v110b5 using(true) with check(true);
create table aos_probe_private_v110b5.execution_boundary(slot boolean primary key check(slot),execution_db_sha256 text not null check(execution_db_sha256 ~ '^[0-9a-f]{64}$' and execution_db_sha256<>repeat('0',64)));
alter table aos_probe_private_v110b5.execution_boundary enable row level security;
revoke all on aos_probe_private_v110b5.execution_boundary from public,anon,authenticated,service_role,aos_probe_executor_v110b5;
grant select on aos_probe_private_v110b5.execution_boundary to aos_probe_executor_v110b5;
create policy aos_b51_boundary_select on aos_probe_private_v110b5.execution_boundary for select to aos_probe_executor_v110b5 using(true);
-- Empty until separately authorized administrator binds actual URL digest.
create table aos_probe_private_v110b5.revoked_permits(permit_sha256 text primary key check(permit_sha256 ~ '^[0-9a-f]{64}$'),revoked_at timestamptz not null default pg_catalog.clock_timestamp());
create table aos_probe_private_v110b5.receipt_evidence(approval_id uuid primary key references public.aos_gemini_probe_v110b(approval_id),evidence jsonb not null check(jsonb_typeof(evidence)='object' and octet_length(evidence::text)<=8192),recorded_at timestamptz not null);
alter table aos_probe_private_v110b5.revoked_permits enable row level security;
alter table aos_probe_private_v110b5.receipt_evidence enable row level security;
revoke all on aos_probe_private_v110b5.revoked_permits,aos_probe_private_v110b5.receipt_evidence from public,anon,authenticated,service_role,aos_probe_executor_v110b5;
grant select on aos_probe_private_v110b5.revoked_permits to aos_probe_executor_v110b5;
grant insert on aos_probe_private_v110b5.receipt_evidence to aos_probe_executor_v110b5;
create policy aos_b5_revocation_select on aos_probe_private_v110b5.revoked_permits for select to aos_probe_executor_v110b5 using(true);
create policy aos_b5_evidence_insert on aos_probe_private_v110b5.receipt_evidence for insert to aos_probe_executor_v110b5 with check(true);
-- The existing validated finish remains invoker-only and becomes private-role callable only.
create or replace function public.aos_gemini_finish_v110b(p_owner uuid,p_approval uuid,p_receipt jsonb)
returns boolean language plpgsql security invoker set search_path='' as $fn$
begin
 if p_receipt is null or jsonb_typeof(p_receipt)<>'object' or octet_length(p_receipt::text)>8192 then return false; end if;
 if jsonb_typeof(p_receipt->'usage') is distinct from 'object' then return false; end if;
 if p_receipt->>'version' is distinct from 'AOS_GEMINI_PLANNER_V110B'
  or p_receipt->>'mode' is distinct from 'PUBLIC_SYNTHETIC_ONLY'
  or p_receipt->>'approval_id' is distinct from p_approval::text
  or p_receipt->'billing_settled' is distinct from 'false'::jsonb
  or p_receipt->'actual_billed_usd_micros' is distinct from 'null'::jsonb
  or p_receipt->'execution_permission' is distinct from 'false'::jsonb
  or p_receipt->'ledger_write_permission' is distinct from 'false'::jsonb
  or p_receipt->'model_promotion_enabled' is distinct from 'false'::jsonb
  or p_receipt->'source_verified' is distinct from 'false'::jsonb
  or coalesce(p_receipt->>'receipt_sha256','') !~ '^[0-9a-f]{64}$'
  or not (p_receipt ?& array['version','mode','approval_id','model','request_sha256','payload_sha256','status','usage','served_model','plan_sha256','network_attempted','http_status','latency_ms','reserved_assumed_usd_micros','actual_billed_usd_micros','billing_settled','source_verified','execution_permission','ledger_write_permission','model_promotion_enabled','receipt_sha256'])
  or (select count(*) from pg_catalog.jsonb_object_keys(p_receipt))<>21
  or coalesce(p_receipt->>'status','') not in ('TRANSPORT_UNCERTAIN','PRE_SEND_BLOCKED','APPROVAL_EXPIRED','PROVIDER_ERROR','RESPONSE_BLOCKED','MODEL_MISMATCH','ACCOUNTING_UNKNOWN','ACCOUNTING_LIMIT_EXCEEDED','PROVIDER_REFUSAL','PROVIDER_INCOMPLETE','PLAN_REJECTED','PUBLIC_PLAN_VALIDATED')
  or not ((p_receipt->'usage') ?& array['input_tokens','output_tokens','reasoning_tokens','cached_input_tokens','total_tokens'])
  or (select count(*) from pg_catalog.jsonb_object_keys(p_receipt->'usage'))<>5
  or coalesce(p_receipt->>'request_sha256','') !~ '^[0-9a-f]{64}$'
  or (p_receipt->>'status'='PUBLIC_PLAN_VALIDATED' and coalesce(p_receipt->>'plan_sha256','') !~ '^[0-9a-f]{64}$')
  or (p_receipt->>'status'<>'PUBLIC_PLAN_VALIDATED' and p_receipt->'plan_sha256' is distinct from 'null'::jsonb)
 then return false; end if;
 -- Reject nested data in scalar receipt fields; preserve unknown usage.
 if jsonb_typeof(p_receipt->'version')<>'string'
  or jsonb_typeof(p_receipt->'mode')<>'string'
  or jsonb_typeof(p_receipt->'approval_id')<>'string'
  or jsonb_typeof(p_receipt->'model')<>'string'
  or jsonb_typeof(p_receipt->'status')<>'string'
  or jsonb_typeof(p_receipt->'receipt_sha256')<>'string'
  or jsonb_typeof(p_receipt->'request_sha256')<>'string'
  or jsonb_typeof(p_receipt->'payload_sha256')<>'string'
  or (p_receipt->>'status'='PUBLIC_PLAN_VALIDATED' and jsonb_typeof(p_receipt->'plan_sha256')<>'string')
  or jsonb_typeof(p_receipt->'network_attempted')<>'boolean'
  or jsonb_typeof(p_receipt->'reserved_assumed_usd_micros')<>'number'
  or (p_receipt->'served_model'<>'null'::jsonb and
      (jsonb_typeof(p_receipt->'served_model')<>'string' or
       p_receipt->>'served_model' !~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$'))
  or (p_receipt->'http_status'<>'null'::jsonb and
      (jsonb_typeof(p_receipt->'http_status')<>'number' or
       p_receipt->>'http_status' !~ '^[1-5][0-9]{2}$'))
  or (p_receipt->'latency_ms'<>'null'::jsonb and
      (jsonb_typeof(p_receipt->'latency_ms')<>'number' or
       p_receipt->>'latency_ms' !~ '^(0|[1-9][0-9]{0,9})$'))
  or exists(select 1 from pg_catalog.jsonb_each(p_receipt->'usage') as u(k,v)
       where v<>'null'::jsonb and
       (jsonb_typeof(v)<>'number' or v::text !~ '^(0|[1-9][0-9]{0,9})$'))
 then return false; end if;
 if exists(select 1 from pg_catalog.jsonb_each(p_receipt->'usage') as u(k,v)
       where v<>'null'::jsonb and nullif(v::text,'null')::numeric>2147483647)
 then return false; end if;
 if p_receipt->>'status'='PUBLIC_PLAN_VALIDATED' then
  if p_receipt->'network_attempted' is distinct from 'true'::jsonb
   or p_receipt->'http_status' is distinct from '200'::jsonb
   or p_receipt->'latency_ms'='null'::jsonb
   or p_receipt->'served_model'='null'::jsonb
   or (p_receipt->'usage')->'input_tokens'='null'::jsonb
   or (p_receipt->'usage')->'output_tokens'='null'::jsonb
   or (p_receipt->'usage')->'reasoning_tokens'='null'::jsonb
   or (p_receipt->'usage')->'total_tokens'='null'::jsonb
  then return false; end if;
  if ((p_receipt->'usage')->>'output_tokens')::numeric>512
   or ((p_receipt->'usage')->>'total_tokens')::numeric<>
      ((p_receipt->'usage')->>'input_tokens')::numeric+
      ((p_receipt->'usage')->>'output_tokens')::numeric+
      ((p_receipt->'usage')->>'reasoning_tokens')::numeric
   or ((p_receipt->'usage')->>'cached_input_tokens')::numeric>
      ((p_receipt->'usage')->>'input_tokens')::numeric
  then return false; end if;
 end if;
 update public.aos_gemini_probe_v110b set state='RECORDED',recorded_at=pg_catalog.clock_timestamp(),receipt=p_receipt
 where slot and state='CLAIMED' and owner_id=p_owner and approval_id=p_approval
  and model=p_receipt->>'model' and payload_sha256=p_receipt->>'payload_sha256'
  and to_jsonb(reserved_micros)=p_receipt->'reserved_assumed_usd_micros'
  and (p_receipt->>'status'<>'PUBLIC_PLAN_VALIDATED' or
    (expected_served_model=p_receipt->>'served_model'
     and ((p_receipt->'usage')->>'input_tokens')::numeric<=input_upper
     and ((p_receipt->'usage')->>'output_tokens')::numeric+
         ((p_receipt->'usage')->>'reasoning_tokens')::numeric<=output_upper));
 return found;
end;
$fn$;

revoke all on function public.aos_gemini_claim_v110b(uuid,uuid,text,text),public.aos_gemini_finish_v110b(uuid,uuid,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) to aos_probe_executor_v110b5;
-- Full immutable approval + signed permit digest compared in the actual atomic UPDATE.
create function aos_probe_private_v110b5.claim(p_expected jsonb)
returns jsonb language plpgsql security definer set search_path='' as $fn$
declare r public.aos_gemini_probe_v110b%rowtype;
begin
 if p_expected is null or jsonb_typeof(p_expected)<>'object' or octet_length(p_expected::text)>4096 or jsonb_typeof(p_expected->'expires_at') is distinct from 'string' then return null; end if;
 update public.aos_gemini_probe_v110b t set state='CLAIMED',claimed_at=pg_catalog.clock_timestamp()
 where t.slot and t.state='APPROVED'
 and t.expires_at=(p_expected->>'expires_at')::timestamptz
 and t.expires_at>pg_catalog.clock_timestamp() and t.expires_at<=pg_catalog.clock_timestamp()+interval '24 hours'
 and (to_jsonb(t)-array['slot','state','claimed_at','recorded_at','receipt','expires_at'])=(p_expected-'expires_at')
 and exists(select 1 from aos_probe_private_v110b5.execution_boundary b where b.slot and b.execution_db_sha256=t.execution_db_sha256)
 and not exists(select 1 from aos_probe_private_v110b5.revoked_permits v where v.permit_sha256=t.review_permit_sha256)
 returning * into r;
 if not found then return null; end if;
 return to_jsonb(r)-array['slot','state','claimed_at','recorded_at','receipt','review_permit_sha256','execution_db_sha256'];
end $fn$;
create function aos_probe_private_v110b5.confirm(p_expected jsonb)
returns boolean language plpgsql security definer set search_path='' as $fn$
begin
 if p_expected is null or jsonb_typeof(p_expected)<>'object' or octet_length(p_expected::text)>4096 or jsonb_typeof(p_expected->'expires_at') is distinct from 'string' then return false; end if;
 return exists(select 1 from public.aos_gemini_probe_v110b t where t.slot and t.state='CLAIMED'
 and t.expires_at=(p_expected->>'expires_at')::timestamptz and t.expires_at>pg_catalog.clock_timestamp()
 and (to_jsonb(t)-array['slot','state','claimed_at','recorded_at','receipt','expires_at'])=(p_expected-'expires_at')
 and exists(select 1 from aos_probe_private_v110b5.execution_boundary b where b.slot and b.execution_db_sha256=t.execution_db_sha256)
 and not exists(select 1 from aos_probe_private_v110b5.revoked_permits v where v.permit_sha256=t.review_permit_sha256));
end $fn$;
create function aos_probe_private_v110b5.finish(p_owner uuid,p_approval uuid,p_receipt jsonb,p_evidence jsonb)
returns boolean language plpgsql security definer set search_path='' as $fn$
declare r public.aos_gemini_probe_v110b%rowtype;
begin
 if p_owner is null or p_approval is null or p_receipt is null or p_evidence is null or jsonb_typeof(p_evidence)<>'object' or octet_length(p_evidence::text)>8192 then return false; end if;
 if not (p_evidence ?& array['version','receipt_sha256','review_permit_sha256','project_ref_sha256','execution_db_sha256','credential_version','deployment_source_sha256','approved_cap_micros','provider_response_id_sha256','service_tier','tool_prompt_tokens','evidence_sha256'])
 or (select count(*) from pg_catalog.jsonb_object_keys(p_evidence))<>12
 or p_evidence->>'version' is distinct from 'AOS_RECEIPT_EVIDENCE_V110B51'
 or p_evidence->>'receipt_sha256' is distinct from p_receipt->>'receipt_sha256'
 or exists(select 1 from pg_catalog.unnest(array['receipt_sha256','review_permit_sha256','project_ref_sha256','execution_db_sha256','deployment_source_sha256','evidence_sha256']) k where jsonb_typeof(p_evidence->k) is distinct from 'string' or coalesce(p_evidence->>k,'') !~ '^[0-9a-f]{64}$' or p_evidence->>k=repeat('0',64))
 or jsonb_typeof(p_evidence->'credential_version') is distinct from 'string' or coalesce(p_evidence->>'credential_version','') !~ '^[A-Za-z0-9._-]{1,64}$'
 or jsonb_typeof(p_evidence->'approved_cap_micros') is distinct from 'number' or coalesce(p_evidence->>'approved_cap_micros','') !~ '^[1-9][0-9]{0,5}$'
 or (p_evidence->'provider_response_id_sha256'<>'null'::jsonb and (jsonb_typeof(p_evidence->'provider_response_id_sha256')<>'string' or p_evidence->>'provider_response_id_sha256' !~ '^[0-9a-f]{64}$'))
 or (p_evidence->'service_tier'<>'null'::jsonb and (jsonb_typeof(p_evidence->'service_tier')<>'string' or p_evidence->>'service_tier' !~ '^[A-Z][A-Z0-9_]{0,31}$'))
 or (p_evidence->'tool_prompt_tokens'<>'null'::jsonb and (jsonb_typeof(p_evidence->'tool_prompt_tokens')<>'number' or p_evidence->>'tool_prompt_tokens' !~ '^(0|[1-9][0-9]{0,9})$' or (p_evidence->>'tool_prompt_tokens')::numeric>2147483647))
 then return false; end if;
 select * into r from public.aos_gemini_probe_v110b where slot and state='CLAIMED' and owner_id=p_owner and approval_id=p_approval for update;
 if not found or r.review_permit_sha256<>p_evidence->>'review_permit_sha256' or r.execution_db_sha256<>p_evidence->>'execution_db_sha256' or (p_evidence->>'approved_cap_micros')::integer not between r.reserved_micros and 100000 then return false; end if;
 if p_receipt->>'status'='PUBLIC_PLAN_VALIDATED' and (p_evidence->'provider_response_id_sha256'='null'::jsonb or p_evidence->>'service_tier' is distinct from 'STANDARD' or p_evidence->'tool_prompt_tokens' is distinct from '0'::jsonb) then return false; end if;
 if p_receipt->>'status' in ('PRE_SEND_BLOCKED','APPROVAL_EXPIRED') then
  if p_receipt->'network_attempted' is distinct from 'false'::jsonb or p_receipt->'http_status' is distinct from 'null'::jsonb or p_receipt->'latency_ms' is distinct from 'null'::jsonb or p_receipt->'served_model' is distinct from 'null'::jsonb or p_evidence->'provider_response_id_sha256' is distinct from 'null'::jsonb or p_evidence->'service_tier' is distinct from 'null'::jsonb or p_evidence->'tool_prompt_tokens' is distinct from 'null'::jsonb or jsonb_typeof(p_receipt->'usage') is distinct from 'object' then return false; end if;
  if exists(select 1 from pg_catalog.jsonb_each(p_receipt->'usage') u where u.value<>'null'::jsonb) then return false; end if;
 end if;
 if not public.aos_gemini_finish_v110b(p_owner,p_approval,p_receipt) then return false; end if;
 insert into aos_probe_private_v110b5.receipt_evidence(approval_id,evidence,recorded_at)
 select t.approval_id,p_evidence,t.recorded_at from public.aos_gemini_probe_v110b t where t.approval_id=p_approval and t.state='RECORDED';
 return true;
end $fn$;
-- Set function ACLs before transferring ownership.
revoke all on all functions in schema aos_probe_private_v110b5 from public,anon,authenticated,service_role;
grant execute on function aos_probe_private_v110b5.claim(jsonb),aos_probe_private_v110b5.confirm(jsonb),aos_probe_private_v110b5.finish(uuid,uuid,jsonb,jsonb) to service_role;
alter function aos_probe_private_v110b5.claim(jsonb) owner to aos_probe_executor_v110b5;
alter function aos_probe_private_v110b5.confirm(jsonb) owner to aos_probe_executor_v110b5;
alter function aos_probe_private_v110b5.finish(uuid,uuid,jsonb,jsonb) owner to aos_probe_executor_v110b5;
revoke create on schema aos_probe_private_v110b5 from aos_probe_executor_v110b5;
do $$ begin
 if not (select rolsuper from pg_catalog.pg_roles where rolname=current_user) then
  execute pg_catalog.format('REVOKE aos_probe_executor_v110b5 FROM %I GRANTED BY CURRENT_USER',current_user);
  if pg_has_role(current_user,'aos_probe_executor_v110b5','SET') or pg_has_role(current_user,'aos_probe_executor_v110b5','USAGE') then raise exception 'AOS temporary membership remains'; end if;
 end if;
end $$;
-- Only invoker wrappers in exposed public schema. Service-only grants.
create function public.aos_gemini_claim_v110b5(p_expected jsonb) returns jsonb language sql security invoker set search_path='' as $$ select aos_probe_private_v110b5.claim(p_expected) $$;
create function public.aos_gemini_confirm_v110b5(p_expected jsonb) returns boolean language sql security invoker set search_path='' as $$ select aos_probe_private_v110b5.confirm(p_expected) $$;
create function public.aos_gemini_finish_v110b5(p_owner uuid,p_approval uuid,p_receipt jsonb,p_evidence jsonb) returns boolean language sql security invoker set search_path='' as $$ select aos_probe_private_v110b5.finish(p_owner,p_approval,p_receipt,p_evidence) $$;
revoke all on function public.aos_gemini_claim_v110b5(jsonb),public.aos_gemini_confirm_v110b5(jsonb),public.aos_gemini_finish_v110b5(uuid,uuid,jsonb,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.aos_gemini_claim_v110b5(jsonb),public.aos_gemini_confirm_v110b5(jsonb),public.aos_gemini_finish_v110b5(uuid,uuid,jsonb,jsonb) to service_role;
do $$ begin
 if has_table_privilege('service_role','aos_probe_private_v110b5.execution_boundary','INSERT,UPDATE,DELETE')
 or has_any_column_privilege('service_role','public.aos_gemini_probe_v110b','UPDATE')
 or has_table_privilege('service_role','public.aos_gemini_probe_v110b','INSERT')
 or has_table_privilege('service_role','public.aos_gemini_probe_v110b','DELETE')
 or pg_has_role('service_role','aos_probe_executor_v110b5','MEMBER')
 or pg_has_role('anon','aos_probe_executor_v110b5','MEMBER')
 or pg_has_role('authenticated','aos_probe_executor_v110b5','MEMBER')
 or has_function_privilege('service_role','public.aos_gemini_claim_v110b(uuid,uuid,text,text)','EXECUTE')
 or has_function_privilege('service_role','public.aos_gemini_finish_v110b(uuid,uuid,jsonb)','EXECUTE')
 then raise exception 'AOS effective privilege mismatch'; end if;
end $$;
-- Verify required effective permissions, not merely successful GRANT statements.
-- Any missing prerequisite aborts the transaction before COMMIT.
do $$ begin
 if not pg_catalog.has_schema_privilege('aos_probe_executor_v110b5','public','USAGE')
 or not pg_catalog.has_schema_privilege('aos_probe_executor_v110b5','aos_probe_private_v110b5','USAGE')
 or not pg_catalog.has_table_privilege('aos_probe_executor_v110b5','public.aos_gemini_probe_v110b','SELECT')
 or exists(select 1 from pg_catalog.unnest(array['state','claimed_at','recorded_at','receipt']) as c(col)
     where not pg_catalog.has_column_privilege('aos_probe_executor_v110b5','public.aos_gemini_probe_v110b',c.col,'UPDATE'))
 or not pg_catalog.has_table_privilege('aos_probe_executor_v110b5','aos_probe_private_v110b5.execution_boundary','SELECT')
 or not pg_catalog.has_table_privilege('aos_probe_executor_v110b5','aos_probe_private_v110b5.revoked_permits','SELECT')
 or not pg_catalog.has_table_privilege('aos_probe_executor_v110b5','aos_probe_private_v110b5.receipt_evidence','INSERT')
 or not pg_catalog.has_function_privilege('aos_probe_executor_v110b5','public.aos_gemini_finish_v110b(uuid,uuid,jsonb)','EXECUTE')
 or not pg_catalog.has_schema_privilege('service_role','public','USAGE')
 or not pg_catalog.has_schema_privilege('service_role','aos_probe_private_v110b5','USAGE')
 or not pg_catalog.has_table_privilege('service_role','public.aos_gemini_probe_v110b','SELECT')
 or exists(select 1 from pg_catalog.unnest(array[
     'public.aos_gemini_claim_v110b5(jsonb)','public.aos_gemini_confirm_v110b5(jsonb)',
     'public.aos_gemini_finish_v110b5(uuid,uuid,jsonb,jsonb)',
     'aos_probe_private_v110b5.claim(jsonb)','aos_probe_private_v110b5.confirm(jsonb)',
     'aos_probe_private_v110b5.finish(uuid,uuid,jsonb,jsonb)']) as f(sig)
     where not pg_catalog.has_function_privilege('service_role',f.sig,'EXECUTE'))
 then raise exception 'AOS required effective privilege missing' using errcode='42501'; end if;
end $$;
commit;
notify pgrst,'reload schema';

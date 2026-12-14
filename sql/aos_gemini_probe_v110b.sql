-- Proposed manual migration: one approved AOS public probe, no seeded approval.
-- Do not run on production without separate owner approval. AGENT untouched.
begin;
create table public.aos_gemini_probe_v110b (
 slot boolean primary key default true check(slot),
 approval_id uuid not null unique,
 owner_id uuid not null,
 model text not null check(model in ('gemini-2.5-flash','gemini-3.8-flash','gemini-4-hydrogen','gemini-4-neon')),
 expected_served_model text not null check(expected_served_model ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$'),
 payload_sha256 text not null check(payload_sha256 ~ '^[0-9a-f]{64}$'),
 rate_card_sha256 text not null check(rate_card_sha256 ~ '^[0-9a-f]{64}$'),
 expires_at timestamptz not null,
 input_upper integer not null check(input_upper between 1 and 32768),
 output_upper integer not null check(output_upper between 512 and 32768),
 input_rate bigint not null check(input_rate between 1 and 10000000000),
 output_rate bigint not null check(output_rate between 1 and 10000000000),
 reserved_micros integer not null check(reserved_micros between 1 and 100000),
 check(reserved_micros = ceil((input_upper::numeric*input_rate+output_upper::numeric*output_rate)/1000000)),
 state text not null default 'APPROVED' check(state in ('APPROVED','CLAIMED','RECORDED')),
 claimed_at timestamptz,
 recorded_at timestamptz,
 receipt jsonb,
 check((state='APPROVED' and claimed_at is null and recorded_at is null and receipt is null)
    or (state='CLAIMED' and claimed_at is not null and recorded_at is null and receipt is null)
    or (state='RECORDED' and claimed_at is not null and recorded_at is not null and receipt is not null)),
 check(receipt is null or (jsonb_typeof(receipt)='object' and octet_length(receipt::text)<=8192))
);
alter table public.aos_gemini_probe_v110b enable row level security;
revoke all on public.aos_gemini_probe_v110b from public,anon,authenticated,service_role;
grant select on public.aos_gemini_probe_v110b to service_role;
grant update(state,claimed_at,recorded_at,receipt) on public.aos_gemini_probe_v110b to service_role;
-- Service role cannot insert or delete approvals through this table grant.
create function public.aos_gemini_claim_v110b(p_owner uuid,p_approval uuid,p_model text,p_payload text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare r public.aos_gemini_probe_v110b%rowtype;
begin
 update public.aos_gemini_probe_v110b
 set state='CLAIMED',claimed_at=pg_catalog.clock_timestamp()
 where slot and state='APPROVED' and owner_id=p_owner and approval_id=p_approval
   and model=p_model and payload_sha256=p_payload
   and expires_at>pg_catalog.clock_timestamp()
   and expires_at<=pg_catalog.clock_timestamp()+interval '24 hours'
 returning * into r;
 if not found then return null; end if;
 return jsonb_build_object('approval_id',r.approval_id,'owner_id',r.owner_id,
  'model',r.model,'expected_served_model',r.expected_served_model,'payload_sha256',r.payload_sha256,
  'rate_card_sha256',r.rate_card_sha256,'expires_at',r.expires_at,'input_upper',r.input_upper,
  'output_upper',r.output_upper,'input_rate',r.input_rate,'output_rate',r.output_rate,'reserved_micros',r.reserved_micros);
end;
$fn$;
create function public.aos_gemini_finish_v110b(p_owner uuid,p_approval uuid,p_receipt jsonb)
returns boolean language plpgsql security invoker set search_path='' as $fn$
begin
 if p_receipt is null or jsonb_typeof(p_receipt)<>'object' or octet_length(p_receipt::text)>8192
  or p_receipt->>'version' is distinct from 'AOS_GEMINI_PLANNER_V110B'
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
  or coalesce(p_receipt->>'status','') not in ('TRANSPORT_UNCERTAIN','APPROVAL_EXPIRED','PROVIDER_ERROR','RESPONSE_BLOCKED','MODEL_MISMATCH','ACCOUNTING_UNKNOWN','ACCOUNTING_LIMIT_EXCEEDED','PROVIDER_REFUSAL','PROVIDER_INCOMPLETE','PLAN_REJECTED','PUBLIC_PLAN_VALIDATED')
  or jsonb_typeof(p_receipt->'usage') is distinct from 'object'
  or not ((p_receipt->'usage') ?& array['input_tokens','output_tokens','reasoning_tokens','cached_input_tokens','total_tokens'])
  or (select count(*) from pg_catalog.jsonb_object_keys(p_receipt->'usage'))<>5
  or coalesce(p_receipt->>'request_sha256','') !~ '^[0-9a-f]{64}
 then return false; end if;
 update public.aos_gemini_probe_v110b set state='RECORDED',recorded_at=pg_catalog.clock_timestamp(),receipt=p_receipt
 where slot and state='CLAIMED' and owner_id=p_owner and approval_id=p_approval
  and model=p_receipt->>'model' and payload_sha256=p_receipt->>'payload_sha256'
  and to_jsonb(reserved_micros)=p_receipt->'reserved_assumed_usd_micros'
  and (p_receipt->>'status'<>'PUBLIC_PLAN_VALIDATED' or expected_served_model=p_receipt->>'served_model');
 return found;
end;
$fn$;
revoke all on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) from public,anon,authenticated;
revoke all on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) from public,anon,authenticated;
grant execute on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) to service_role;
grant execute on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) to service_role;
commit;
notify pgrst,'reload schema';

  or (p_receipt->>'status'='PUBLIC_PLAN_VALIDATED' and coalesce(p_receipt->>'plan_sha256','') !~ '^[0-9a-f]{64}
 then return false; end if;
 update public.aos_gemini_probe_v110b set state='RECORDED',recorded_at=pg_catalog.clock_timestamp(),receipt=p_receipt
 where slot and state='CLAIMED' and owner_id=p_owner and approval_id=p_approval
  and model=p_receipt->>'model' and payload_sha256=p_receipt->>'payload_sha256'
  and to_jsonb(reserved_micros)=p_receipt->'reserved_assumed_usd_micros';
 return found;
end;
$fn$;
revoke all on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) from public,anon,authenticated;
revoke all on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) from public,anon,authenticated;
grant execute on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) to service_role;
grant execute on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) to service_role;
commit;
notify pgrst,'reload schema';
)
  or (p_receipt->>'status'<>'PUBLIC_PLAN_VALIDATED' and p_receipt->'plan_sha256' is distinct from 'null'::jsonb)
 then return false; end if;
 update public.aos_gemini_probe_v110b set state='RECORDED',recorded_at=pg_catalog.clock_timestamp(),receipt=p_receipt
 where slot and state='CLAIMED' and owner_id=p_owner and approval_id=p_approval
  and model=p_receipt->>'model' and payload_sha256=p_receipt->>'payload_sha256'
  and to_jsonb(reserved_micros)=p_receipt->'reserved_assumed_usd_micros';
 return found;
end;
$fn$;
revoke all on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) from public,anon,authenticated;
revoke all on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) from public,anon,authenticated;
grant execute on function public.aos_gemini_claim_v110b(uuid,uuid,text,text) to service_role;
grant execute on function public.aos_gemini_finish_v110b(uuid,uuid,jsonb) to service_role;
commit;
notify pgrst,'reload schema';

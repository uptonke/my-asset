-- 1.8.0.12 independent, owner-filtered service-only inference audit.
begin;
create table if not exists public.agent_inference_audit_v1812 (
 request_id uuid primary key references public.agent_gemini_usage_v1805(request_id),
 owner_id uuid not null,
 created_at timestamptz not null default clock_timestamp(),
 model text not null,
 model_version text,
 prompt_version text not null,
 contract_version text not null,
 validator_version text not null,
 unified boolean not null,
 candidate_ids jsonb not null check(jsonb_typeof(candidate_ids)='array'),
 response_schema jsonb not null check(jsonb_typeof(response_schema)='object'),
 prompt_sha256 text not null check(prompt_sha256 ~ '^[0-9a-f]{64}$'),
 result text not null check(result in ('PENDING','PASS','FAIL')),
 reason text not null check(length(reason)<=100),
 raw_state text not null check(raw_state in ('EMPTY','RETAINED','OVERSIZE','SENSITIVE_BLOCKED')),
 raw_text text check(length(raw_text)<=24000),
 input_tokens integer check(input_tokens>=0), output_tokens integer check(output_tokens>=0),
 thought_tokens integer check(thought_tokens>=0), total_tokens integer check(total_tokens>=0),
 check((raw_state='RETAINED')=(raw_text is not null))
);
alter table public.agent_inference_audit_v1812 enable row level security;
revoke all on public.agent_inference_audit_v1812 from public,anon,authenticated;
grant select,insert,update,delete on public.agent_inference_audit_v1812 to service_role;
create index if not exists agent_inference_audit_v1812_owner_time on public.agent_inference_audit_v1812(owner_id,created_at desc);
commit;
notify pgrst,'reload schema';

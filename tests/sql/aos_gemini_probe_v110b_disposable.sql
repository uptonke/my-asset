-- DISPOSABLE PostgreSQL ONLY, after installing proposed SQL. Never production.
-- Requires roles anon, authenticated, service_role (with BYPASSRLS), and admin.
begin;
do $$
begin
 if has_table_privilege('anon','public.aos_gemini_probe_v110b','SELECT')
 or has_table_privilege('authenticated','public.aos_gemini_probe_v110b','SELECT')
 or has_function_privilege('anon','public.aos_gemini_claim_v110b(uuid,uuid,text,text)','EXECUTE')
 or has_function_privilege('authenticated','public.aos_gemini_finish_v110b(uuid,uuid,jsonb)','EXECUTE')
 or has_table_privilege('service_role','public.aos_gemini_probe_v110b','INSERT')
 or has_table_privilege('service_role','public.aos_gemini_probe_v110b','DELETE')
 or has_column_privilege('service_role','public.aos_gemini_probe_v110b','reserved_micros','UPDATE')
 then raise exception 'privilege mismatch'; end if;
end $$;
insert into public.aos_gemini_probe_v110b
(approval_id,owner_id,model,expected_served_model,payload_sha256,rate_card_sha256,expires_at,input_upper,output_upper,input_rate,output_rate,reserved_micros)
values ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','gemini-2.5-flash','gemini-2.5-flash',repeat('a',64),repeat('b',64),clock_timestamp()+interval '1 hour',4096,1024,1000000,2000000,6144);
set local role service_role;
do $$
declare a jsonb; r jsonb;
begin
 a:=public.aos_gemini_claim_v110b('00000000-0000-4000-8000-000000000003','00000000-0000-4000-8000-000000000002','gemini-2.5-flash',repeat('a',64));
 if a is not null then raise exception 'wrong owner claimed'; end if;
 a:=public.aos_gemini_claim_v110b('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','gemini-2.5-flash',repeat('a',64));
 if a is null or (a->>'reserved_micros')::int<>6144 then raise exception 'claim missing'; end if;
 a:=public.aos_gemini_claim_v110b('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','gemini-2.5-flash',repeat('a',64));
 if a is not null then raise exception 'duplicate claim'; end if;
 if public.aos_gemini_finish_v110b('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','{}'::jsonb) then raise exception 'invalid receipt accepted'; end if;
 r:=jsonb_build_object('version','AOS_GEMINI_PLANNER_V110B','mode','PUBLIC_SYNTHETIC_ONLY','approval_id','00000000-0000-4000-8000-000000000002','model','gemini-2.5-flash','request_sha256',repeat('c',64),'payload_sha256',repeat('a',64),'status','PUBLIC_PLAN_VALIDATED','usage',jsonb_build_object('input_tokens',100,'output_tokens',50,'reasoning_tokens',10,'cached_input_tokens',null,'total_tokens',160),'served_model','gemini-2.5-flash','plan_sha256',repeat('d',64),'network_attempted',true,'http_status',200,'latency_ms',10,'reserved_assumed_usd_micros',6144,'actual_billed_usd_micros',null,'billing_settled',false,'source_verified',false,'execution_permission',false,'ledger_write_permission',false,'model_promotion_enabled',false,'receipt_sha256',repeat('e',64));
 if not public.aos_gemini_finish_v110b('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002',r) then raise exception 'valid fixture finish rejected'; end if;
 if public.aos_gemini_finish_v110b('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002',r) then raise exception 'duplicate finish'; end if;
 if not exists(select 1 from public.aos_gemini_probe_v110b where state='RECORDED' and receipt=r) then raise exception 'readback mismatch'; end if;
end $$;
reset role;
rollback;

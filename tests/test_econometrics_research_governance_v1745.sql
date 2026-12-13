-- Disposable database only, after v174 and v1745 migrations.
begin;
do $test$
declare
 b text:='c3ludGhldGlj'; h text; p jsonb; m text; mh text; ans jsonb; r1 uuid:='00000000-0000-0000-0000-000000000001'; r2 uuid:='00000000-0000-0000-0000-000000000002';
begin
 if has_function_privilege('anon','public.archive_econ_research_v1745(uuid,text,text,jsonb)','execute')
 or has_function_privilege('authenticated','public.archive_econ_research_v1745(uuid,text,text,jsonb)','execute')
 or not has_function_privilege('service_role','public.archive_econ_research_v1745(uuid,text,text,jsonb)','execute')
 or has_table_privilege('service_role','public.econ_research_blocks_v1745','insert')
 or has_table_privilege('service_role','public.econ_research_receipts_v1745','update')
 or has_table_privilege('authenticated','public.econ_research_receipts_v1745','select')
 or has_table_privilege('anon','public.econ_research_blocks_v1745','select') then raise exception 'PRIVILEGE_TEST_FAILED'; end if;
 h:=encode(sha256(convert_to(b,'UTF8')),'hex');
 p:=jsonb_build_object('version','ECON_1.7.4.1-1.7.4.5','report_id',r1,'commit',repeat('a',40),
 'codec','CANONICAL_JSON_ZLIB_BASE64_V1','research_only',true,'execution_permission',false,'ranking_permission',false,
 'model_promotion_permission',false,'pit_permission',false,'inference_permission',false,'holdout_status','CONTAMINATED_HOLDOUT','refs',jsonb_build_object('metadata',h));
 m:=p::text; mh:=encode(sha256(convert_to(m,'UTF8')),'hex');
 ans:=public.archive_econ_research_v1745(r1,m,mh,jsonb_build_object(h,b));
 if ans->>'status'<>'ARCHIVED' or (ans->>'new_block_bytes')::int<>length(b) then raise exception 'FIRST_WRITE'; end if;
 ans:=public.archive_econ_research_v1745(r1,m,mh,jsonb_build_object(h,b));
 if ans->>'status'<>'ALREADY_ARCHIVED' then raise exception 'REPLAY'; end if;
 begin
   perform public.archive_econ_research_v1745(r1,m,mh,jsonb_build_object(h,b||'x'));
   raise exception 'TAMPER_ACCEPTED';
 exception when others then if sqlerrm<>'INVALID_BLOCKS' then raise; end if; end;
 begin
   perform public.archive_econ_research_v1745(r1,m,mh,'{}'::jsonb);
   raise exception 'MISSING_BLOCK_ACCEPTED';
 exception when others then if sqlerrm<>'INVALID_BLOCKS' then raise; end if; end;
 p:=jsonb_set(p,'{report_id}',to_jsonb(r2));
 m:=p::text; mh:=encode(sha256(convert_to(m,'UTF8')),'hex');
 ans:=public.archive_econ_research_v1745(r2,m,mh,jsonb_build_object(h,b));
 if ans->>'status'<>'ARCHIVED' or (ans->>'new_block_bytes')::int<>0 then raise exception 'DEDUP'; end if;
 p:=jsonb_set(p,'{commit}',to_jsonb(repeat('b',40)));
 m:=p::text; mh:=encode(sha256(convert_to(m,'UTF8')),'hex');
 begin
   perform public.archive_econ_research_v1745(r2,m,mh,jsonb_build_object(h,b));
   raise exception 'CONFLICT_ACCEPTED';
 exception when others then if sqlerrm<>'RECEIPT_CONFLICT' then raise; end if; end;
 if (select count(*) from public.econ_research_receipts_v1745)<>2
 or (select count(*) from public.econ_research_blocks_v1745)<>1 then raise exception 'ATOMICITY'; end if;
end;
$test$;
rollback;

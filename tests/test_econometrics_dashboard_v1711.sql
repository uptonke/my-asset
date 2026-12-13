-- Disposable PostgreSQL only. Requires test owner/auth/portfolio fixtures.
begin;
do $$
declare rid uuid:='00000000-0000-4000-8000-000000000001'; rid2 uuid:='00000000-0000-4000-8000-000000000002';
 p jsonb; s text; h text; a jsonb; b jsonb; c jsonb;
begin
 if has_table_privilege('anon','public.econ_dashboard_v1711','SELECT')
 or not has_table_privilege('authenticated','public.econ_dashboard_v1711','SELECT')
 or has_table_privilege('authenticated','public.econ_dashboard_v1711','INSERT,UPDATE,DELETE,TRUNCATE')
 or has_table_privilege('service_role','public.econ_dashboard_v1711','INSERT,UPDATE,DELETE,TRUNCATE')
 or has_function_privilege('authenticated','public.archive_econ_dashboard_v1711(uuid,text,text,text,integer)','EXECUTE')
 or has_function_privilege('anon','public.get_econ_dashboard_v1711()','EXECUTE')
 or not has_function_privilege('authenticated','public.get_econ_dashboard_v1711()','EXECUTE')
 or not has_function_privilege('service_role','public.archive_econ_dashboard_v1711(uuid,text,text,text,integer)','EXECUTE')
 then raise exception 'DASHBOARD_PRIVILEGES';end if;
 p:=jsonb_build_object('report_id',rid,'version','ECON_DASHBOARD_V1711','commit',repeat('a',40),
 'source_sections_sha256',repeat('b',64),'status','RESEARCH_ONLY','research_only',true,
 'execution_permission',false,'ranking_permission',false,'model_promotion_permission',false,'pit_permission',false,
 'inference_permission',false,'historical_search_complete',false,'holdout_status','CONTAMINATED_HOLDOUT',
 'formal',jsonb_build_object('dsr','BLOCKED_INCOMPLETE_TRIAL_REGISTRY','pbo','BLOCKED_NO_ADMITTED_TRIAL_FAMILY','rc','BLOCKED_NO_ADMITTED_TRIAL_FAMILY','spa','BLOCKED_NO_ADMITTED_TRIAL_FAMILY'),
 'registry',jsonb_build_object('independent_trial_count',null),'forward','{}'::jsonb,'robustness','{}'::jsonb,'placebo','{}'::jsonb,'calendar','{}'::jsonb);
 s:=p::text;h:=encode(sha256(convert_to(s,'UTF8')),'hex');
 insert into public.portfolio_db(id,performance_attribution) values(1,jsonb_build_object('report_id',rid,'commit_sha',repeat('a',40),
 'financial_econometrics',jsonb_build_object('report_id',rid,'status','RESEARCH_ONLY')));
 begin
   perform public.archive_econ_dashboard_v1711(rid,s,h,'ARCHIVED',10);
   raise exception 'ACCEPTED_FALSE_ARCHIVE';
 exception when others then if sqlerrm<>'DASHBOARD_ARCHIVE_MISMATCH' then raise;end if;end;
 a:=public.archive_econ_dashboard_v1711(rid,s,h,'ARCHIVE_BLOCKED',10);
 b:=public.archive_econ_dashboard_v1711(rid,s,h,'ARCHIVE_BLOCKED',10);
 if a->>'status'<>'ARCHIVED' or b->>'status'<>'ALREADY_ARCHIVED' then raise exception 'DASHBOARD_IDEMPOTENCE';end if;
 c:=public.get_econ_dashboard_v1711();
 if c->>'archive_status'<>'ARCHIVE_BLOCKED' or c->>'summary_text'<>s or c->>'summary_sha256'<>h
 or c->'capacity'->'latest_full_new_bytes' is distinct from 'null'::jsonb then raise exception 'DASHBOARD_PROJECTION';end if;
 begin
   perform public.archive_econ_dashboard_v1711(rid2,s,h,'ARCHIVE_BLOCKED',10);
   raise exception 'ACCEPTED_WRONG_ID';
 exception when others then if sqlerrm<>'INVALID_DASHBOARD_CONTRACT' then raise;end if;end;
 p:=jsonb_set(p,'{inference_permission}','true');s:=p::text;h:=encode(sha256(convert_to(s,'UTF8')),'hex');
 begin
   perform public.archive_econ_dashboard_v1711(rid,s,h,'ARCHIVE_BLOCKED',10);
   raise exception 'ACCEPTED_PERMISSION';
 exception when others then if sqlerrm<>'INVALID_DASHBOARD_CONTRACT' then raise;end if;end;
end $$;
set local role authenticated;
select set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000010',true);
do $$ begin if public.get_econ_dashboard_v1711() is null then raise exception 'OWNER_READ_BLOCKED';end if;end $$;
select set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000011',true);
do $$ begin if public.get_econ_dashboard_v1711() is not null then raise exception 'NONOWNER_READ';end if;end $$;
reset role;
rollback;

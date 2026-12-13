\set ON_ERROR_STOP on
create role anon nologin;
create role authenticated nologin;
create role service_role nologin;
create schema auth;
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
grant usage on schema auth to authenticated;
\ir ../sql/agent_research_telemetry_v1861.sql
-- Preexisting receipt remains valid and untouched.
insert into public.agent_research_telemetry_v1861(owner_id,lane,mode,run_id,run_attempt,started_at,finished_at,status,reason,health)
 values('11111111-1111-4111-8111-111111111111','SHADOW','DRY_RUN','1',1,now(),now(),'PASS','SHADOW_DRY_RUN_PASS','{"nav_date":"2026-12-05"}');
\ir ../sql/agent_research_detail_v1918.sql
\ir ../sql/agent_research_detail_v1918.sql
do $$ begin
 if not exists(select 1 from public.agent_research_telemetry_v1861 where run_id='1' and research_detail_v191 is null) then raise exception 'historical receipt changed';end if;
 if has_table_privilege('authenticated','public.agent_research_telemetry_v1861','insert') or has_table_privilege('anon','public.agent_research_telemetry_v1861','select') or has_table_privilege('service_role','public.agent_research_telemetry_v1861','update') then raise exception 'permissions changed';end if;
end $$;
insert into public.agent_research_telemetry_v1861(owner_id,lane,mode,run_id,run_attempt,started_at,finished_at,status,reason,health,research_detail_v191)
 values('11111111-1111-4111-8111-111111111111','SHADOW','DRY_RUN','2',1,now(),now(),'PASS','SHADOW_DRY_RUN_PASS','{"nav_date":"2026-12-05"}',
 '{"version":"CRO_RESEARCH_DETAIL_V1918","nav_date":"2026-12-05","health":{"nav_date":"2026-12-05","cross_module_preview":{},"cro_review_preview":{}},"selection":{"contract":"CRO_REVIEW_SELECTION_V191","provider_permission":false,"execution_permission":false}}');
do $$ begin
 begin
 update public.agent_research_telemetry_v1861 set research_detail_v191=jsonb_set(research_detail_v191,'{nav_date}','"2026-12-06"') where run_id='2';
 raise exception 'mismatched anchor accepted';
 exception when check_violation then null;end;
 begin
 update public.agent_research_telemetry_v1861 set research_detail_v191=research_detail_v191||jsonb_build_object('padding',repeat('x',17000)) where run_id='2';
 raise exception 'oversized detail accepted';
 exception when check_violation then null;end;
 begin
 update public.agent_research_telemetry_v1861 set mode='LIVE' where run_id='2';
 raise exception 'live detail accepted';
 exception when check_violation then null;end;
end $$;
-- Expanded capacity is specific to research-only cash receipts, not legacy receipts.
do $cash_capacity$ declare original jsonb; expanded jsonb; begin
 select research_detail_v191 into original from public.agent_research_telemetry_v1861 where run_id='2';
 expanded:=jsonb_set(original,'{health,cash_reconciliation}',jsonb_build_object(
  'version','CRO_CASH_RECONCILIATION_V195','research_only',true,
  'execution_permission',false,'ranking_permission',false,'ledger_write_permission',false,
  'padding',repeat('x',17000)));
 update public.agent_research_telemetry_v1861 set research_detail_v191=expanded where run_id='2';
 if (select octet_length(research_detail_v191::text) from public.agent_research_telemetry_v1861 where run_id='2')<=16384 then raise exception 'expanded fixture not exercised';end if;
 begin
  update public.agent_research_telemetry_v1861 set research_detail_v191=jsonb_set(expanded,'{health,cash_reconciliation,execution_permission}','true') where run_id='2';
  raise exception 'execution-enabled expanded receipt accepted';
 exception when check_violation then null;end;
 begin
  update public.agent_research_telemetry_v1861 set research_detail_v191=jsonb_set(expanded,'{health,cash_reconciliation,padding}',to_jsonb(repeat('x',33000))) where run_id='2';
  raise exception 'oversized cash receipt accepted';
 exception when check_violation then null;end;
 update public.agent_research_telemetry_v1861 set research_detail_v191=original where run_id='2';
end $cash_capacity$;
-- Separate module retains the original detail limit, permissions and row identity.
do $stat_module$ declare d jsonb; v jsonb; begin
 select research_detail_v191 into d from public.agent_research_telemetry_v1861 where run_id='2';
 update public.agent_research_telemetry_v1861 set research_detail_v191=jsonb_set(d,'{health,nav_research_lanes}',jsonb_build_object('detail_sha256',repeat('a',64))) where run_id='2';
 v:=jsonb_build_object('version','CRO_STAT_UNCERTAINTY_V197','nav_date','2026-12-05','run_id','2','run_attempt',1,'detail_sha256',repeat('a',64),'research_only',true,'ranking_permission',false,'execution_permission',false,'ledger_write_permission',false,'pit_permission',false,'rows','[]'::jsonb);
 update public.agent_research_telemetry_v1861 set stat_uncertainty_v197=v where run_id='2';
 begin
 update public.agent_research_telemetry_v1861 set stat_uncertainty_v197=jsonb_set(v,'{run_id}','"3"') where run_id='2';
 raise exception 'mismatched run accepted'; exception when check_violation then null; end;
 begin
 update public.agent_research_telemetry_v1861 set stat_uncertainty_v197=jsonb_set(v,'{ranking_permission}','true') where run_id='2';
 raise exception 'ranking enabled module accepted'; exception when check_violation then null; end;
 begin
 update public.agent_research_telemetry_v1861 set stat_uncertainty_v197=v||jsonb_build_object('padding',repeat('x',17000)) where run_id='2';
 raise exception 'oversized module accepted'; exception when check_violation then null; end;
 begin
 update public.agent_research_telemetry_v1861 set stat_uncertainty_v197=jsonb_set(v,'{detail_sha256}',to_jsonb(repeat('b',64))) where run_id='2';
 raise exception 'mismatched source accepted'; exception when check_violation then null; end;
end $stat_module$;
do $quality_module$ declare v jsonb; begin
 v:=jsonb_build_object('version','CRO_DECISION_QUALITY_V198','nav_date','2026-12-05','run_id','2','run_attempt',1,'research_only',true,'ranking_permission',false,'execution_permission',false,'ledger_write_permission',false,'pit_permission',false);
 update public.agent_research_telemetry_v1861 set decision_quality_v198=v where run_id='2';
 begin
 update public.agent_research_telemetry_v1861 set decision_quality_v198=jsonb_set(v,'{execution_permission}','true') where run_id='2';
 raise exception 'execution allowed'; exception when check_violation then null;end;
 begin
 update public.agent_research_telemetry_v1861 set decision_quality_v198=jsonb_set(v,'{run_id}','"3"') where run_id='2';
 raise exception 'wrong run accepted'; exception when check_violation then null;end;
end $quality_module$;
do $prospective_module$ declare v jsonb; begin
 update public.agent_research_telemetry_v1861 set decision_quality_v198=decision_quality_v198||jsonb_build_object('trial_key',repeat('c',64)) where run_id='2';
 v:=jsonb_build_object('version','CRO_PROSPECTIVE_V199','nav_date','2026-12-05','run_id','2','run_attempt',1,'quality_trial_key',repeat('c',64),'research_only',true,'ranking_permission',false,'execution_permission',false,'ledger_write_permission',false,'pit_permission',false,
 'registration',jsonb_build_object('nav_date','2026-12-05','run_id','2','run_attempt',1,'trial_key',repeat('c',64)));
 update public.agent_research_telemetry_v1861 set prospective_v199=v where run_id='2';
 begin
 update public.agent_research_telemetry_v1861 set prospective_v199=jsonb_set(v,'{quality_trial_key}','"wrong"') where run_id='2';
 raise exception 'wrong quality source accepted'; exception when check_violation then null;end;
 begin
 insert into public.agent_research_telemetry_v1861(owner_id,lane,mode,run_id,run_attempt,started_at,finished_at,status,reason,health,research_detail_v191,decision_quality_v198,prospective_v199)
 select owner_id,lane,mode,'3',run_attempt,started_at,finished_at,status,reason,health,research_detail_v191,
 jsonb_set(decision_quality_v198,'{run_id}','"3"'),jsonb_set(jsonb_set(prospective_v199,'{run_id}','"3"'),'{registration,run_id}','"3"')
 from public.agent_research_telemetry_v1861 where run_id='2';
 raise exception 'duplicate prospective cohort accepted'; exception when unique_violation then null;end;
end $prospective_module$;
do $auto_guard$ declare v jsonb; begin
 insert into public.agent_auto_slot_claim_v1910(owner_id,slot_date,run_id,run_attempt,trigger)
 values('11111111-1111-4111-8111-111111111111','2026-12-05','2',1,'workflow_run');
 begin
 insert into public.agent_auto_slot_claim_v1910(owner_id,slot_date,run_id,run_attempt,trigger)
 values('11111111-1111-4111-8111-111111111111','2026-12-05','3',1,'schedule');
 raise exception 'duplicate automatic slot accepted'; exception when unique_violation then null;end;
 v:=jsonb_build_object('version','CRO_AUTONOMOUS_GUARD_V1910','run_id','2','run_attempt',1,'trigger','manual','worker_status','PASS','worker_reason','SHADOW_DRY_RUN_PASS',
 'research_only',true,'ranking_permission',false,'execution_permission',false,'ledger_write_permission',false,'pit_permission',false,'provider_permission',false,'automatic_retry_permission',false);
 update public.agent_research_telemetry_v1861 set autonomous_guard_v1910=v where run_id='2';
 begin
 update public.agent_research_telemetry_v1861 set autonomous_guard_v1910=jsonb_set(v,'{provider_permission}','true') where run_id='2';
 raise exception 'provider permission accepted'; exception when check_violation then null;end;
 begin
 update public.agent_research_telemetry_v1861 set autonomous_guard_v1910=jsonb_set(v,'{worker_status}','"FAILED"') where run_id='2';
 raise exception 'worker status mismatch accepted'; exception when check_violation then null;end;
end $auto_guard$;
-- V1912 release gate: verify append-only claims and telemetry privileges for every role.
do $v1912_privileges$ declare t text; p text; begin
 foreach t in array array['public.agent_auto_slot_claim_v1910','public.agent_research_telemetry_v1861'] loop
  if not has_table_privilege('authenticated',t,'SELECT') then raise exception 'owner read privilege missing: %',t; end if;
  foreach p in array array['INSERT','UPDATE','DELETE','TRUNCATE'] loop
   if has_table_privilege('authenticated',t,p) then raise exception 'authenticated write privilege: % %',t,p;end if;
  end loop;
  foreach p in array array['SELECT','INSERT','UPDATE','DELETE','TRUNCATE'] loop
   if has_table_privilege('anon',t,p) then raise exception 'anonymous privilege: % %',t,p;end if;
  end loop;
  foreach p in array array['UPDATE','DELETE','TRUNCATE'] loop
   if has_table_privilege('service_role',t,p) then raise exception 'service role mutation privilege: % %',t,p;end if;
  end loop;
 end loop;
end $v1912_privileges$;
set role authenticated;
select set_config('request.jwt.claim.sub','11111111-1111-4111-8111-111111111111',false);
do $owner_receipt$ begin if (select count(*) from public.agent_research_telemetry_v1861)<>2 then raise exception 'owner cannot read';end if;end $owner_receipt$;
do $v1912_owner$ begin
 if (select count(*) from public.agent_auto_slot_claim_v1910)<>1 then raise exception 'owner cannot read own slot';end if;
 begin
  delete from public.agent_auto_slot_claim_v1910;
  raise exception 'authenticated delete accepted';
 exception when insufficient_privilege then null;end;
 begin
  update public.agent_research_telemetry_v1861 set status='FAILED';
  raise exception 'authenticated update accepted';
 exception when insufficient_privilege then null;end;
end $v1912_owner$;
select set_config('request.jwt.claim.sub','22222222-2222-4222-8222-222222222222',false);
do $$ begin if (select count(*) from public.agent_research_telemetry_v1861)<>0 then raise exception 'cross-owner leak';end if;end $$;
do $slot_owner$ begin if (select count(*) from public.agent_auto_slot_claim_v1910)<>0 then raise exception 'cross-owner claim leak';end if;end $slot_owner$;
reset role;

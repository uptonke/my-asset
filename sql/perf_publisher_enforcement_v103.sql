-- V103 strict publication boundary candidate. Explicit separate installation only.
-- Prerequisites: reviewed V102, V103 claim/receipt, PUB V133/V135 schemas.
BEGIN;
DO $preflight$
BEGIN
 IF to_regprocedure('public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb)') IS NULL
 OR to_regprocedure('public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb)') IS NULL
 OR to_regclass('attribution_detail_private.econometrics_seals_v135') IS NULL THEN
  RAISE EXCEPTION 'PERF strict publication prerequisites missing';
 END IF;
END $preflight$;
-- Legacy finalization cannot remain a service-role alternative to sealed publication.
REVOKE ALL ON FUNCTION public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb) FROM PUBLIC,anon,authenticated,service_role;
DO $legacy_acl$
BEGIN
 IF has_function_privilege('service_role','public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE')
 OR has_function_privilege('anon','public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE')
 OR has_function_privilege('authenticated','public.finalize_econometrics_report_v133(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE') THEN RAISE EXCEPTION 'PERF legacy finalizer ACL drift'; END IF;
END $legacy_acl$;
-- Final-row guard covers old callers and direct report writes, not only a Python entrypoint.
-- NULL invalidation and unchanged report fields remain permitted.
CREATE FUNCTION public.perf_guard_parent_v103() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $parent_guard$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; b jsonb; m jsonb; req uuid;
BEGIN
 IF NEW.id<>1 OR NEW.performance_attribution IS NULL THEN RETURN NULL; END IF;
 IF TG_OP='UPDATE' THEN
  IF NEW.performance_attribution IS NOT DISTINCT FROM OLD.performance_attribution THEN RETURN NULL; END IF;
 END IF;
 -- Parent already locked: refuse lock contention instead of reversing wait order.
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE NOWAIT;
 b:=NEW.performance_attribution->'perf_publication_v103';
 m:=NEW.performance_attribution->'financial_econometrics';
 IF c.owner_run IS NULL OR jsonb_typeof(b) IS DISTINCT FROM 'object'
 OR NOT (b ? 'request_id') OR b IS DISTINCT FROM jsonb_build_object('run_id',c.owner_run,'attempt',c.owner_attempt,'head_sha',c.owner_head,'request_id',b->'request_id')
 OR NEW.performance_attribution->>'commit_sha' IS DISTINCT FROM c.owner_head
 OR NEW.performance_attribution->>'report_id' IS NULL
 OR NEW.performance_attribution->>'report_id' IS DISTINCT FROM m->>'report_id' THEN RAISE EXCEPTION 'PERF publisher fence rejected'; END IF;
 IF b->'request_id' IS DISTINCT FROM 'null'::jsonb THEN
  req:=(b->>'request_id')::uuid;
  PERFORM 1 FROM public.perf_report_control_v102 WHERE singleton AND state='TRACKED' AND request_id=req AND run_id=c.owner_run AND attempt=c.owner_attempt AND head_sha=c.owner_head FOR UPDATE NOWAIT;
  IF NOT FOUND THEN RAISE EXCEPTION 'PERF tracked request fence rejected'; END IF;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM attribution_detail_private.econometrics_seals_v135 s WHERE s.row_id=NEW.id AND s.report_id::text=m->>'report_id' AND s.detail_sha256=m->>'detail_sha256' AND s.part_count=(m->>'part_count')::integer AND s.detail_bytes=(m->>'detail_bytes')::integer AND s.detail_version=m->>'version' AND s.detail_status=m->>'status')
 OR m->>'storage' IS DISTINCT FROM 'SPLIT_V1' OR m->>'detail_format' IS DISTINCT FROM 'CHUNKED_JSON_V1'
 OR m->'research_only' IS DISTINCT FROM 'true'::jsonb OR m->'execution_permission' IS DISTINCT FROM 'false'::jsonb THEN
  RAISE EXCEPTION 'PERF matching seal required';
 END IF;
 RETURN NULL;
END $parent_guard$;
REVOKE ALL ON FUNCTION public.perf_guard_parent_v103() FROM PUBLIC,anon,authenticated,service_role;
CREATE TRIGGER perf_guard_parent_v103 AFTER INSERT OR UPDATE ON public.portfolio_db
FOR EACH ROW EXECUTE FUNCTION public.perf_guard_parent_v103();
-- Old observe(success) and direct state changes cannot skip exact receipt checks.
CREATE FUNCTION public.perf_guard_success_v103() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $success_guard$
DECLARE parent jsonb;
BEGIN
 IF NEW.state<>'COMPLETED' OR NEW.outcome IS DISTINCT FROM 'success' THEN RETURN NEW; END IF;
 SELECT performance_attribution INTO STRICT parent FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF NOT EXISTS(SELECT 1 FROM public.perf_publication_receipt_v103 r
  WHERE r.request_id=NEW.request_id AND r.run_id=NEW.run_id AND r.attempt=NEW.attempt AND r.head_sha=NEW.head_sha
  AND parent->'perf_publication_v103'=jsonb_build_object('run_id',r.run_id,'attempt',r.attempt,'head_sha',r.head_sha,'request_id',r.request_id)
  AND parent->>'report_id'=r.report_id::text AND parent->>'commit_sha'=r.head_sha
  AND parent#>>'{production_diagnostics,source_fingerprint}'=r.source_fingerprint
  AND parent#>>'{financial_econometrics,report_id}'=r.report_id::text
  AND parent#>>'{financial_econometrics,detail_sha256}'=r.detail_sha256) THEN
  RAISE EXCEPTION 'PERF success requires exact active receipt';
 END IF;
 RETURN NEW;
END $success_guard$;
REVOKE ALL ON FUNCTION public.perf_guard_success_v103() FROM PUBLIC,anon,authenticated,service_role;
CREATE TRIGGER perf_guard_success_v103 BEFORE INSERT OR UPDATE ON public.perf_report_control_v102
FOR EACH ROW EXECUTE FUNCTION public.perf_guard_success_v103();
-- Remove raw mutation grants in strict mode; keep only reviewed narrow RPCs.
-- The ordinary release path needs a persisted receipt. A no-publication or
-- interrupted run must be recovered by the independent terminal observer.
CREATE OR REPLACE FUNCTION public.perf_publisher_transition_v103(p_action text,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $strict_claim$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE;
BEGIN
 IF p_run IS NULL OR p_run<=0 OR p_attempt IS NULL OR p_attempt<=0 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{40}$' THEN RAISE EXCEPTION 'invalid publisher identity'; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF p_action='claim' THEN
  IF c.owner_run IS NOT NULL OR EXISTS(SELECT 1 FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND (attempt>=p_attempt OR head_sha<>p_head)) THEN RETURN false; END IF;
  INSERT INTO public.perf_publisher_history_v103(run_id,attempt,head_sha) VALUES(p_run,p_attempt,p_head);
  UPDATE public.perf_publisher_claim_v103 SET owner_run=p_run,owner_attempt=p_attempt,owner_head=p_head WHERE singleton;
  RETURN true;
 ELSIF p_action='release' THEN
  IF c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head
   OR NOT EXISTS(SELECT 1 FROM public.perf_publication_receipt_v103 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head) THEN RETURN false; END IF;
  UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL WHERE singleton;
  RETURN true;
 END IF;
 RAISE EXCEPTION 'invalid publisher action';
END $strict_claim$;
ALTER FUNCTION public.perf_claim_controller_v103(uuid,bigint,integer,text) SECURITY DEFINER;
ALTER FUNCTION public.perf_claim_controller_v103(uuid,bigint,integer,text) SET search_path TO pg_catalog;
ALTER FUNCTION public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text) SECURITY DEFINER;
ALTER FUNCTION public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text) SET search_path TO pg_catalog;
ALTER FUNCTION public.perf_report_transition_v102(text,uuid,bigint,integer,text,timestamptz,text,integer) SECURITY DEFINER;
ALTER FUNCTION public.perf_report_transition_v102(text,uuid,bigint,integer,text,timestamptz,text,integer) SET search_path TO pg_catalog;
ALTER FUNCTION public.perf_complete_publication_v103(uuid,bigint,integer,text,timestamptz) SECURITY DEFINER;
ALTER FUNCTION public.perf_complete_publication_v103(uuid,bigint,integer,text,timestamptz) SET search_path TO pg_catalog;
REVOKE UPDATE ON public.perf_publisher_claim_v103,public.perf_report_control_v102 FROM service_role;
REVOKE INSERT ON public.perf_publisher_history_v103,public.perf_publication_receipt_v103,public.perf_report_events_v102 FROM service_role;
DO $mutation_acl$
DECLARE t regclass;
BEGIN
 FOREACH t IN ARRAY ARRAY['public.perf_publisher_claim_v103'::regclass,'public.perf_report_control_v102'::regclass,'public.perf_publisher_history_v103'::regclass,'public.perf_publication_receipt_v103'::regclass,'public.perf_report_events_v102'::regclass] LOOP
  IF has_table_privilege('service_role',t,'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER') THEN RAISE EXCEPTION 'PERF strict mutation ACL drift'; END IF;
 END LOOP;
END $mutation_acl$;
COMMIT;

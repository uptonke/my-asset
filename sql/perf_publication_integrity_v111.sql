-- V111 F01/F08: candidate only. Requires V110 strict stack and separately provisioned roles.
-- No production installation authorization. All functions/relations created by the reviewed migration owner.
BEGIN;
DO $preflight$
DECLARE r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['perf_publication_writer_v111','perf_publication_verifier_v111'] LOOP
  IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcanlogin AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication)
   OR pg_has_role('service_role',r,'MEMBER') OR pg_has_role('anon',r,'MEMBER') OR pg_has_role('authenticated',r,'MEMBER')
   OR pg_has_role('perf_recovery_observer_v103',r,'MEMBER') OR pg_has_role(r,'service_role','MEMBER')
   OR pg_has_role(r,'authenticated','MEMBER') OR pg_has_role(r,'perf_recovery_observer_v103','MEMBER')
   OR has_table_privilege(r,'public.portfolio_db','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
  THEN RAISE EXCEPTION 'PERF V111 role isolation required'; END IF;
 END LOOP;
 IF pg_has_role('perf_publication_writer_v111','perf_publication_verifier_v111','MEMBER') OR pg_has_role('perf_publication_verifier_v111','perf_publication_writer_v111','MEMBER')
 OR NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_guard_parent_v103' AND tgenabled IN ('O','A'))
 OR to_regclass('public.perf_publisher_noop_events_v110') IS NULL THEN RAISE EXCEPTION 'PERF V111 strict prerequisites'; END IF;
END $preflight$;
CREATE TABLE public.perf_publication_commits_v111 (
 run_id bigint NOT NULL, attempt integer NOT NULL, head_sha text NOT NULL, request_id uuid,
 report_id uuid NOT NULL UNIQUE, parent_sha256 text NOT NULL CHECK(parent_sha256 ~ '^[0-9a-f]{64}$'),
 source_sha256 text NOT NULL CHECK(source_sha256 ~ '^[0-9a-f]{64}$'),
 detail_sha256 text NOT NULL CHECK(detail_sha256 ~ '^[0-9a-f]{64}$'),
 committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt), FOREIGN KEY(run_id,attempt) REFERENCES public.perf_publisher_history_v103(run_id,attempt)
);
CREATE TABLE public.perf_publication_readbacks_v111 (
 run_id bigint NOT NULL, attempt integer NOT NULL, verified_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt), FOREIGN KEY(run_id,attempt) REFERENCES public.perf_publication_commits_v111(run_id,attempt)
);
-- Single-use transaction permit is inaccessible to all execution roles; never a caller-set GUC.
CREATE TABLE public.perf_publication_permit_v111 (
 txid bigint PRIMARY KEY, parent_sha256 text NOT NULL
);
ALTER TABLE public.perf_publication_commits_v111 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perf_publication_readbacks_v111 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perf_publication_permit_v111 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_publication_commits_v111,public.perf_publication_readbacks_v111,public.perf_publication_permit_v111 FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE FUNCTION public.perf_require_finalize_v111() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $gate$
BEGIN
 IF NEW.id<>1 OR NEW.performance_attribution IS NULL THEN RETURN NULL; END IF;
 IF TG_OP='UPDATE' AND NEW.performance_attribution IS NOT DISTINCT FROM OLD.performance_attribution THEN RETURN NULL; END IF;
 DELETE FROM public.perf_publication_permit_v111 WHERE txid=txid_current()
  AND parent_sha256=encode(sha256(convert_to(NEW.performance_attribution::text,'UTF8')),'hex');
 IF NOT FOUND THEN RAISE EXCEPTION 'PERF canonical finalize required'; END IF;
 RETURN NULL;
END $gate$;
REVOKE ALL ON FUNCTION public.perf_require_finalize_v111() FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE TRIGGER perf_require_finalize_v111 AFTER INSERT OR UPDATE ON public.portfolio_db
FOR EACH ROW EXECUTE FUNCTION public.perf_require_finalize_v111();
CREATE FUNCTION public.perf_finalize_publication_v111(p_row_id bigint,p_ledger jsonb,p_history jsonb,p_policy jsonb,p_previous_generated_at text,p_report jsonb)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog SET statement_timeout='60s' AS $final$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE;
 j public.perf_publication_commits_v111%ROWTYPE; req uuid; rid uuid; ph text; sh text; dh text; parent jsonb;
BEGIN
 IF p_row_id IS DISTINCT FROM 1 OR jsonb_typeof(p_report) IS DISTINCT FROM 'object' THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NULL THEN RETURN false; END IF;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF v.state IN ('RESERVED','TRACKED') THEN
  IF v.state<>'TRACKED' OR v.run_id IS DISTINCT FROM c.owner_run OR v.attempt IS DISTINCT FROM c.owner_attempt OR v.head_sha IS DISTINCT FROM c.owner_head THEN RETURN false; END IF;
  req:=v.request_id;
 END IF;
 IF p_report->'perf_publication_v103' IS DISTINCT FROM jsonb_build_object('run_id',c.owner_run,'attempt',c.owner_attempt,'head_sha',c.owner_head,'request_id',req)
 OR p_report->>'commit_sha' IS DISTINCT FROM c.owner_head THEN RETURN false; END IF;
 rid:=(p_report->>'report_id')::uuid;
 dh:=p_report#>>'{financial_econometrics,detail_sha256}';
 IF rid IS NULL OR p_report#>>'{financial_econometrics,report_id}' IS DISTINCT FROM rid::text OR dh IS NULL OR dh !~ '^[0-9a-f]{64}$'
 OR coalesce(p_report#>>'{production_diagnostics,source_fingerprint}','') !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
 ph:=encode(sha256(convert_to(p_report::text,'UTF8')),'hex');
 sh:=encode(sha256(convert_to(jsonb_build_array(p_ledger,p_history,p_policy)::text,'UTF8')),'hex');
 SELECT * INTO j FROM public.perf_publication_commits_v111 WHERE run_id=c.owner_run AND attempt=c.owner_attempt;
 IF FOUND THEN
  IF j.parent_sha256 IS DISTINCT FROM ph OR j.source_sha256 IS DISTINCT FROM sh OR j.report_id IS DISTINCT FROM rid OR j.request_id IS DISTINCT FROM req THEN RETURN false; END IF;
  -- A committed report may be acknowledged, never resurrected after invalidation or replacement.
  SELECT performance_attribution INTO STRICT parent FROM public.portfolio_db WHERE id=1 FOR UPDATE;
  IF parent IS DISTINCT FROM p_report THEN RETURN false; END IF;
 END IF;
 -- Permit and V135 CAS are in one transaction. V135 also reassembles the actual detail digest.
 INSERT INTO public.perf_publication_permit_v111 VALUES(txid_current(),ph);
 IF public.finalize_econometrics_report_v135(p_row_id,p_ledger,p_history,p_policy,p_previous_generated_at,p_report) IS DISTINCT FROM true THEN
  DELETE FROM public.perf_publication_permit_v111 WHERE txid=txid_current();
  RETURN false;
 END IF;
 DELETE FROM public.perf_publication_permit_v111 WHERE txid=txid_current(); -- exact idempotent retry may not update the parent
 SELECT performance_attribution INTO STRICT parent FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF parent IS DISTINCT FROM p_report THEN RAISE EXCEPTION 'PERF committed parent mismatch'; END IF;
 INSERT INTO public.perf_publication_commits_v111(run_id,attempt,head_sha,request_id,report_id,parent_sha256,source_sha256,detail_sha256)
 VALUES(c.owner_run,c.owner_attempt,c.owner_head,req,rid,ph,sh,dh) ON CONFLICT(run_id,attempt) DO NOTHING;
 RETURN true;
END $final$;
REVOKE ALL ON FUNCTION public.perf_finalize_publication_v111(bigint,jsonb,jsonb,jsonb,text,jsonb) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_finalize_publication_v111(bigint,jsonb,jsonb,jsonb,text,jsonb) TO perf_publication_writer_v111;
CREATE FUNCTION public.perf_verify_committed_v111(p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog SET statement_timeout='60s' AS $verify$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE; j public.perf_publication_commits_v111%ROWTYPE; parent jsonb; sh text; m jsonb;
BEGIN
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NULL OR c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 SELECT * INTO j FROM public.perf_publication_commits_v111 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF NOT FOUND THEN RETURN false; END IF;
 IF j.request_id IS NOT NULL AND (v.state<>'TRACKED' OR v.request_id IS DISTINCT FROM j.request_id OR v.run_id IS DISTINCT FROM p_run OR v.attempt IS DISTINCT FROM p_attempt OR v.head_sha IS DISTINCT FROM p_head) THEN RETURN false; END IF;
 SELECT performance_attribution,encode(sha256(convert_to(jsonb_build_array(ledger_data::jsonb,history_data::jsonb,attribution_benchmark_policy)::text,'UTF8')),'hex')
 INTO STRICT parent,sh FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF parent IS NULL OR encode(sha256(convert_to(parent::text,'UTF8')),'hex') IS DISTINCT FROM j.parent_sha256 OR sh IS DISTINCT FROM j.source_sha256 THEN RETURN false; END IF;
 m:=parent->'financial_econometrics';
 IF attribution_detail_private.assemble_chunks_v133(1,j.report_id,(m->>'part_count')::integer,(m->>'detail_bytes')::integer,j.detail_sha256) IS NULL THEN RETURN false; END IF;
 IF EXISTS(SELECT 1 FROM public.perf_publication_readbacks_v111 WHERE run_id=p_run AND attempt=p_attempt) THEN RETURN EXISTS(SELECT 1 FROM public.perf_publication_receipt_v103 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head AND report_id=j.report_id); END IF;
 IF public.perf_record_publication_v103(p_run,p_attempt,p_head,j.request_id,j.report_id,parent#>>'{production_diagnostics,source_fingerprint}',j.detail_sha256) IS DISTINCT FROM true THEN RETURN false; END IF;
 INSERT INTO public.perf_publication_readbacks_v111(run_id,attempt) VALUES(p_run,p_attempt);
 RETURN true;
END $verify$;
REVOKE ALL ON FUNCTION public.perf_verify_committed_v111(bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_verify_committed_v111(bigint,integer,text) TO perf_publication_verifier_v111;
-- Historical proof is separate from current report availability. Metadata only.
CREATE FUNCTION public.perf_publication_state_v111(p_run bigint,p_attempt integer,p_head text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $state$
DECLARE j public.perf_publication_commits_v111%ROWTYPE; checked boolean; current_parent boolean;
BEGIN
 SELECT * INTO j FROM public.perf_publication_commits_v111 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF NOT FOUND THEN RETURN jsonb_build_object('state','NO_COMMIT','current_parent_matches',false); END IF;
 SELECT EXISTS(SELECT 1 FROM public.perf_publication_readbacks_v111 WHERE run_id=p_run AND attempt=p_attempt) INTO checked;
 SELECT EXISTS(SELECT 1 FROM public.portfolio_db WHERE id=1
 AND encode(sha256(convert_to(performance_attribution::text,'UTF8')),'hex')=j.parent_sha256
 AND encode(sha256(convert_to(jsonb_build_array(ledger_data::jsonb,history_data::jsonb,attribution_benchmark_policy)::text,'UTF8')),'hex')=j.source_sha256) INTO current_parent;
 RETURN jsonb_build_object('state',CASE WHEN checked THEN 'VERIFIED' ELSE 'COMMITTED_UNVERIFIED' END,'current_parent_matches',current_parent);
END $state$;
REVOKE ALL ON FUNCTION public.perf_publication_state_v111(bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_publication_state_v111(bigint,integer,text) TO service_role,perf_recovery_observer_v103;
-- Prevent a committed but later invalidated report from being misclassified as a clean no-op.
CREATE FUNCTION public.perf_noop_commit_guard_v111() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $noop$
BEGIN
 IF EXISTS(SELECT 1 FROM public.perf_publication_commits_v111 WHERE run_id=NEW.run_id AND attempt=NEW.attempt) THEN RAISE EXCEPTION 'PERF committed run cannot be noop'; END IF;
 RETURN NEW;
END $noop$;
REVOKE ALL ON FUNCTION public.perf_noop_commit_guard_v111() FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE TRIGGER perf_noop_commit_guard_v111 BEFORE INSERT ON public.perf_publisher_noop_events_v110 FOR EACH ROW EXECUTE FUNCTION public.perf_noop_commit_guard_v111();
-- The former raw write paths cannot bypass the new gate. Stage/seal/cleanup remain narrow RPCs.
REVOKE EXECUTE ON FUNCTION public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb),public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_publication_writer_v111,perf_publication_verifier_v111;
ALTER FUNCTION public.stage_econometrics_chunk_v133(bigint,uuid,integer,text,text) SECURITY DEFINER;
ALTER FUNCTION public.seal_econometrics_report_v135(bigint,jsonb) SECURITY DEFINER;
ALTER FUNCTION public.cleanup_econometrics_chunks_v133(bigint) SECURITY DEFINER;
ALTER FUNCTION public.cleanup_econometrics_seals_v135(bigint) SECURITY DEFINER;
REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON attribution_detail_private.econometrics_chunks,attribution_detail_private.econometrics_seals_v135 FROM service_role;
DO $acl$
DECLARE r text; t regclass;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role','perf_recovery_observer_v103','perf_publication_writer_v111','perf_publication_verifier_v111'] LOOP
  FOREACH t IN ARRAY ARRAY['public.perf_publication_commits_v111'::regclass,'public.perf_publication_readbacks_v111'::regclass,'public.perf_publication_permit_v111'::regclass] LOOP
   IF has_table_privilege(r,t,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') THEN RAISE EXCEPTION 'PERF V111 journal ACL drift'; END IF;
  END LOOP;
  IF has_function_privilege(r,'public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE')
   OR has_function_privilege(r,'public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text)','EXECUTE')
   OR (r<>'perf_publication_writer_v111' AND has_function_privilege(r,'public.perf_finalize_publication_v111(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE'))
   OR (r<>'perf_publication_verifier_v111' AND has_function_privilege(r,'public.perf_verify_committed_v111(bigint,integer,text)','EXECUTE'))
   THEN RAISE EXCEPTION 'PERF V111 function ACL drift'; END IF;
 END LOOP;
 IF has_table_privilege('service_role','attribution_detail_private.econometrics_chunks','INSERT,UPDATE,DELETE,TRUNCATE')
 OR has_table_privilege('service_role','attribution_detail_private.econometrics_seals_v135','INSERT,UPDATE,DELETE,TRUNCATE') THEN RAISE EXCEPTION 'PERF V111 raw detail write ACL drift'; END IF;
END $acl$;
COMMIT;

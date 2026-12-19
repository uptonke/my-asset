-- V113 candidate; no live migration authorization. Install atomically with the full strict stack.
BEGIN;
DO $preflight$
BEGIN
 IF to_regclass('public.perf_reconcile_resolutions_v112') IS NULL OR to_regclass('public.perf_publication_readbacks_v111') IS NULL
 OR NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_require_finalize_v111' AND tgenabled IN ('O','A'))
 OR EXISTS(SELECT 1 FROM public.perf_publisher_claim_v103 WHERE owner_run IS NOT NULL)
 OR EXISTS(SELECT 1 FROM public.perf_report_control_v102 WHERE state IN ('RESERVED','TRACKED')) THEN RAISE EXCEPTION 'PERF V113 requires quiescent full strict stack'; END IF;
END $preflight$;
-- Install frozen. Only a separately authorized migration owner may change this state.
CREATE TABLE public.perf_deployment_state_v113(singleton boolean PRIMARY KEY CHECK(singleton), frozen boolean NOT NULL);
INSERT INTO public.perf_deployment_state_v113 VALUES(true,true);
ALTER TABLE public.perf_deployment_state_v113 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_deployment_state_v113 FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE FUNCTION public.perf_deployment_fence_v113() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fence$
BEGIN
 IF TG_TABLE_NAME='perf_publisher_claim_v103' THEN
  IF NEW.owner_run IS NULL OR (TG_OP='UPDATE' AND NEW.owner_run IS NOT DISTINCT FROM OLD.owner_run AND NEW.owner_attempt IS NOT DISTINCT FROM OLD.owner_attempt AND NEW.owner_head IS NOT DISTINCT FROM OLD.owner_head) THEN RETURN NEW; END IF;
 ELSE
  IF NEW.state<>'RESERVED' OR (TG_OP='UPDATE' AND OLD.state='RESERVED' AND NEW.request_id IS NOT DISTINCT FROM OLD.request_id) THEN RETURN NEW; END IF;
 END IF;
 -- Hold shared row lock through admission; freeze waits for already admitted transactions.
 IF (SELECT frozen FROM public.perf_deployment_state_v113 WHERE singleton FOR SHARE) IS DISTINCT FROM false THEN RAISE EXCEPTION 'PERF deployment frozen'; END IF;
 RETURN NEW;
END $fence$;
REVOKE ALL ON FUNCTION public.perf_deployment_fence_v113() FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE TRIGGER perf_deployment_claim_v113 BEFORE INSERT OR UPDATE ON public.perf_publisher_claim_v103 FOR EACH ROW EXECUTE FUNCTION public.perf_deployment_fence_v113();
CREATE TRIGGER perf_deployment_reserve_v113 BEFORE INSERT OR UPDATE ON public.perf_report_control_v102 FOR EACH ROW EXECUTE FUNCTION public.perf_deployment_fence_v113();
-- No ordinary publisher can issue its own verification. Independent verifier completes and releases atomically.
CREATE FUNCTION public.perf_verify_release_v113(p_run bigint,p_attempt integer,p_head text,p_terminal_at timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog SET statement_timeout='60s' AS $verify$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; j public.perf_publication_commits_v111%ROWTYPE; claimed timestamptz;
BEGIN
 IF p_terminal_at IS NULL OR NOT isfinite(p_terminal_at) OR p_terminal_at>clock_timestamp()+interval '5 seconds' THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NULL OR c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 SELECT claimed_at INTO STRICT claimed FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF p_terminal_at<claimed THEN RETURN false; END IF;
 SELECT * INTO j FROM public.perf_publication_commits_v111 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF NOT FOUND OR public.perf_verify_committed_v111(p_run,p_attempt,p_head) IS DISTINCT FROM true THEN RETURN false; END IF;
 IF j.request_id IS NOT NULL THEN
  PERFORM public.perf_complete_publication_v110(j.request_id,p_run,p_attempt,p_head,p_terminal_at);
 END IF;
 IF public.perf_publisher_transition_v103('release',p_run,p_attempt,p_head) IS DISTINCT FROM true THEN RAISE EXCEPTION 'PERF verified release unconfirmed'; END IF;
 RETURN true;
END $verify$;
REVOKE ALL ON FUNCTION public.perf_verify_release_v113(bigint,integer,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_verify_release_v113(bigint,integer,text,timestamptz) TO perf_publication_verifier_v111;
REVOKE EXECUTE ON FUNCTION public.perf_verify_committed_v111(bigint,integer,text) FROM perf_publication_verifier_v111;
DO $acl$
DECLARE r text; f regprocedure:='public.perf_verify_release_v113(bigint,integer,text,timestamptz)'::regprocedure;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role','perf_recovery_observer_v103','perf_reconcile_approver_v112','perf_publication_writer_v111','perf_publication_verifier_v111'] LOOP
  IF has_table_privilege(r,'public.perf_deployment_state_v113','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
  OR has_function_privilege(r,'public.perf_verify_committed_v111(bigint,integer,text)','EXECUTE')
  OR (r<>'perf_publication_verifier_v111' AND has_function_privilege(r,f,'EXECUTE')) THEN RAISE EXCEPTION 'PERF V113 ACL drift'; END IF;
 END LOOP;
END $acl$;
COMMIT;

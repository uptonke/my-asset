-- Disabled candidate; install after V110 admission/proof and V103 recovery.
BEGIN;
CREATE FUNCTION public.perf_recover_publisher_v110(p_run bigint,p_attempt integer,p_head text,p_terminal text,p_terminal_at timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $recover$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE;
BEGIN
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NULL OR c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF v.state='RESERVED' OR (v.state='TRACKED' AND (v.run_id IS DISTINCT FROM p_run OR v.attempt IS DISTINCT FROM p_attempt OR v.head_sha IS DISTINCT FROM p_head)) THEN RETURN false; END IF;
 IF v.run_id=p_run AND v.attempt=p_attempt AND v.head_sha=p_head THEN
  IF v.state='COMPLETED' AND v.outcome IS DISTINCT FROM p_terminal THEN RETURN false; END IF;
  IF p_terminal='success' AND public.perf_verify_publication_v103(v.request_id,p_run,p_attempt,p_head) IS DISTINCT FROM true THEN RETURN false; END IF;
 END IF;
 -- Old recovery validates the terminal timestamp, exact claim and fence and writes its journal.
 -- If the subsequent observation fails, PostgreSQL rolls back the recovery too.
 IF public.perf_recover_publisher_v103(p_run,p_attempt,p_head,p_terminal,p_terminal_at) IS DISTINCT FROM true THEN RETURN false; END IF;
 IF v.state='TRACKED' AND v.run_id=p_run AND v.attempt=p_attempt AND v.head_sha=p_head THEN
  IF p_terminal='success' THEN
   PERFORM public.perf_complete_publication_v110(v.request_id,p_run,p_attempt,p_head,p_terminal_at);
  ELSE
   PERFORM public.perf_report_transition_v102('observe',v.request_id,p_run,p_attempt,p_head,p_terminal_at,p_terminal,NULL);
  END IF;
 END IF;
 RETURN true;
END $recover$;
REVOKE ALL ON FUNCTION public.perf_recover_publisher_v110(bigint,integer,text,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
GRANT EXECUTE ON FUNCTION public.perf_recover_publisher_v110(bigint,integer,text,text,timestamptz) TO perf_recovery_observer_v103;
REVOKE EXECUTE ON FUNCTION public.perf_recover_publisher_v103(bigint,integer,text,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
DO $acl$
DECLARE f regprocedure:='public.perf_recover_publisher_v110(bigint,integer,text,text,timestamptz)'::regprocedure; r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
  IF has_function_privilege(r,f,'EXECUTE') THEN RAISE EXCEPTION 'PERF V110 recovery ACL drift'; END IF;
 END LOOP;
 IF NOT has_function_privilege('perf_recovery_observer_v103',f,'EXECUTE')
 OR has_function_privilege('perf_recovery_observer_v103','public.perf_recover_publisher_v103(bigint,integer,text,text,timestamptz)','EXECUTE') THEN RAISE EXCEPTION 'PERF recovery grant drift'; END IF;
END $acl$;
COMMIT;

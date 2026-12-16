-- F03: historical terminal outcome is immutable evidence, not proof of current report.
-- Install after V110 proof; no live installation authorized.
BEGIN;
CREATE FUNCTION public.perf_read_completed_v111(p_request uuid,p_run bigint,p_attempt integer,p_head text,p_observed timestamptz)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $history$
DECLARE c public.perf_report_control_v102%ROWTYPE; r public.perf_publication_receipt_v103%ROWTYPE;
BEGIN
 SELECT * INTO STRICT c FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF c.state IS DISTINCT FROM 'COMPLETED' OR c.outcome IS DISTINCT FROM 'success'
 OR c.request_id IS DISTINCT FROM p_request OR c.run_id IS DISTINCT FROM p_run
 OR c.attempt IS DISTINCT FROM p_attempt OR c.head_sha IS DISTINCT FROM p_head
 OR p_observed IS NULL OR NOT isfinite(p_observed) OR p_observed<c.observed_at
 OR p_observed>clock_timestamp()+interval '5 seconds' THEN RAISE EXCEPTION 'PERF historical identity unconfirmed'; END IF;
 SELECT * INTO STRICT r FROM public.perf_publication_receipt_v103
 WHERE request_id=p_request AND run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 PERFORM 1 FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'PERF parent unavailable'; END IF;
 IF public.perf_verify_publication_v103(p_request,p_run,p_attempt,p_head) IS DISTINCT FROM true THEN
  RETURN to_jsonb(c)||jsonb_build_object('admitted',false,'publication_state','SUPERSEDED_OR_INVALIDATED');
 END IF;
 RETURN to_jsonb(c)||jsonb_build_object('admitted',false,'publication_state','ACTIVE',
  'publication_proof',jsonb_build_object('request_id',r.request_id,'run_id',r.run_id,'attempt',r.attempt,'head_sha',r.head_sha,'report_id',r.report_id,'source_fingerprint',r.source_fingerprint,'detail_sha256',r.detail_sha256));
END $history$;
REVOKE ALL ON FUNCTION public.perf_read_completed_v111(uuid,bigint,integer,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
GRANT EXECUTE ON FUNCTION public.perf_read_completed_v111(uuid,bigint,integer,text,timestamptz) TO service_role;
DO $acl$
DECLARE f regprocedure:='public.perf_read_completed_v111(uuid,bigint,integer,text,timestamptz)'::regprocedure; r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','perf_recovery_observer_v103'] LOOP
  IF has_function_privilege(r,f,'EXECUTE') THEN RAISE EXCEPTION 'PERF history ACL drift'; END IF;
 END LOOP;
END $acl$;
COMMIT;

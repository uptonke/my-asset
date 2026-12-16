-- Offline V103 receipt candidate. Install only after reviewed coordination schema.
BEGIN;
CREATE TABLE public.perf_publication_receipt_v103 (
 run_id bigint NOT NULL, attempt integer NOT NULL, head_sha text NOT NULL CHECK(head_sha ~ '^[0-9a-f]{40}$'),
 request_id uuid, report_id uuid NOT NULL UNIQUE,
 source_fingerprint text NOT NULL CHECK(source_fingerprint ~ '^[0-9a-f]{64}$'),
 detail_sha256 text NOT NULL CHECK(detail_sha256 ~ '^[0-9a-f]{64}$'),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt),
 FOREIGN KEY(run_id,attempt) REFERENCES public.perf_publisher_history_v103(run_id,attempt)
);
ALTER TABLE public.perf_publication_receipt_v103 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_publication_receipt_v103 FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT,INSERT ON public.perf_publication_receipt_v103 TO service_role;
CREATE FUNCTION public.perf_record_publication_v103(p_run bigint,p_attempt integer,p_head text,p_request uuid,p_report uuid,p_source text,p_detail text)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; parent jsonb; expected jsonb;
BEGIN
 IF p_run IS NULL OR p_attempt IS NULL OR p_head IS NULL OR p_report IS NULL
 OR p_source IS NULL OR p_source !~ '^[0-9a-f]{64}$' OR p_detail IS NULL OR p_detail !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 -- A public UUID is not authority: bind to the durable observed reservation.
 IF p_request IS NOT NULL THEN
  PERFORM 1 FROM public.perf_report_control_v102
   WHERE singleton AND state='TRACKED' AND request_id=p_request AND run_id=p_run AND attempt=p_attempt AND head_sha=p_head FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
 END IF;
 SELECT performance_attribution INTO STRICT parent FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 expected:=jsonb_build_object('run_id',p_run,'attempt',p_attempt,'head_sha',p_head,'request_id',p_request);
 IF parent->'perf_publication_v103' IS DISTINCT FROM expected
 OR parent->>'report_id' IS DISTINCT FROM p_report::text
 OR parent->>'commit_sha' IS DISTINCT FROM p_head
 OR parent#>>'{production_diagnostics,source_fingerprint}' IS DISTINCT FROM p_source
 OR parent#>>'{financial_econometrics,report_id}' IS DISTINCT FROM p_report::text
 OR parent#>>'{financial_econometrics,detail_sha256}' IS DISTINCT FROM p_detail THEN RETURN false; END IF;
 INSERT INTO public.perf_publication_receipt_v103(run_id,attempt,head_sha,request_id,report_id,source_fingerprint,detail_sha256)
 VALUES(p_run,p_attempt,p_head,p_request,p_report,p_source,p_detail);
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text) TO service_role;
DO $guard$
DECLARE t regclass:='public.perf_publication_receipt_v103'::regclass; f regprocedure:='public.perf_record_publication_v103(bigint,integer,text,uuid,uuid,text,text)'::regprocedure; r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
 IF has_table_privilege(r,t,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_function_privilege(r,f,'EXECUTE') THEN RAISE EXCEPTION 'receipt privilege drift'; END IF;
 END LOOP;
 IF EXISTS(SELECT 1 FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=t AND a.grantee NOT IN(c.relowner,(SELECT oid FROM pg_roles WHERE rolname='service_role')))
 OR EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role')))
 OR has_table_privilege('service_role',t,'UPDATE,DELETE,TRUNCATE') THEN RAISE EXCEPTION 'receipt ACL drift'; END IF;
END $guard$;
-- Controller claims require an exact observed reservation in the same transaction.
CREATE FUNCTION public.perf_claim_controller_v103(p_request uuid,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$
BEGIN
 PERFORM 1 FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 PERFORM 1 FROM public.perf_report_control_v102
 WHERE singleton AND state='TRACKED' AND request_id=p_request AND run_id=p_run AND attempt=p_attempt AND head_sha=p_head FOR UPDATE;
 IF NOT FOUND THEN RETURN false; END IF;
 RETURN public.perf_publisher_transition_v103('claim',p_run,p_attempt,p_head);
END $$;
REVOKE ALL ON FUNCTION public.perf_claim_controller_v103(uuid,bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_claim_controller_v103(uuid,bigint,integer,text) TO service_role;
DO $claim_acl$
DECLARE f regprocedure:='public.perf_claim_controller_v103(uuid,bigint,integer,text)'::regprocedure;
BEGIN
 IF has_function_privilege('anon',f,'EXECUTE') OR has_function_privilege('authenticated',f,'EXECUTE')
 OR EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'controller claim ACL drift'; END IF;
END $claim_acl$;
-- Current active receipt check; never returns private report payload or digest.
CREATE FUNCTION public.perf_verify_publication_v103(p_request uuid,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE sql STABLE SECURITY INVOKER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(
  SELECT 1 FROM public.perf_publication_receipt_v103 r
  JOIN public.perf_report_control_v102 c ON c.singleton AND c.request_id=r.request_id
  JOIN public.portfolio_db p ON p.id=1
  WHERE r.request_id=p_request AND r.run_id=p_run AND r.attempt=p_attempt AND r.head_sha=p_head
   AND c.run_id=r.run_id AND c.attempt=r.attempt AND c.head_sha=r.head_sha
   AND c.state IN ('TRACKED','COMPLETED')
   AND p.performance_attribution->'perf_publication_v103'=jsonb_build_object('run_id',r.run_id,'attempt',r.attempt,'head_sha',r.head_sha,'request_id',r.request_id)
   AND p.performance_attribution->>'report_id'=r.report_id::text
   AND p.performance_attribution->>'commit_sha'=r.head_sha
   AND p.performance_attribution#>>'{production_diagnostics,source_fingerprint}'=r.source_fingerprint
   AND p.performance_attribution#>>'{financial_econometrics,report_id}'=r.report_id::text
   AND p.performance_attribution#>>'{financial_econometrics,detail_sha256}'=r.detail_sha256
 );
$$;
REVOKE ALL ON FUNCTION public.perf_verify_publication_v103(uuid,bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_verify_publication_v103(uuid,bigint,integer,text) TO service_role;
DO $verify_acl$
DECLARE f regprocedure:='public.perf_verify_publication_v103(uuid,bigint,integer,text)'::regprocedure;
BEGIN
 IF has_function_privilege('anon',f,'EXECUTE') OR has_function_privilege('authenticated',f,'EXECUTE')
 OR EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'receipt verifier ACL drift'; END IF;
END $verify_acl$;
-- Serialize active-report verification and the success transition.
-- Same control -> portfolio lock ordering as receipt recording.
CREATE FUNCTION public.perf_complete_publication_v103(p_request uuid,p_run bigint,p_attempt integer,p_head text,p_observed timestamptz)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $complete$
BEGIN
 PERFORM 1 FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'PERF reservation unavailable'; END IF;
 PERFORM 1 FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR public.perf_verify_publication_v103(p_request,p_run,p_attempt,p_head) IS DISTINCT FROM true THEN
  RAISE EXCEPTION 'PERF publication unconfirmed';
 END IF;
 RETURN public.perf_report_transition_v102('observe',p_request,p_run,p_attempt,p_head,p_observed,'success',NULL);
END $complete$;
REVOKE ALL ON FUNCTION public.perf_complete_publication_v103(uuid,bigint,integer,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_complete_publication_v103(uuid,bigint,integer,text,timestamptz) TO service_role;
DO $complete_acl$
DECLARE f regprocedure:='public.perf_complete_publication_v103(uuid,bigint,integer,text,timestamptz)'::regprocedure;
BEGIN
 IF has_function_privilege('anon',f,'EXECUTE') OR has_function_privilege('authenticated',f,'EXECUTE')
 OR EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'completion ACL drift'; END IF;
END $complete_acl$;
COMMIT;

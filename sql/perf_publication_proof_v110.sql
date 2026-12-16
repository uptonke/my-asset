-- Offline V110 candidate. Apply only after V103 receipt and strict enforcement review.
-- The existing completion transaction locks the control row and active parent.
-- Return the exact receipt while those locks remain held; no separate proof fetch.
BEGIN;
CREATE FUNCTION public.perf_complete_publication_v110(p_request uuid,p_run bigint,p_attempt integer,p_head text,p_observed timestamptz)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog AS $proof$
DECLARE completed jsonb; proof jsonb;
BEGIN
 completed:=public.perf_complete_publication_v103(p_request,p_run,p_attempt,p_head,p_observed);
 IF completed->>'state' IS DISTINCT FROM 'COMPLETED'
 OR completed->>'outcome' IS DISTINCT FROM 'success'
 OR completed->>'request_id' IS DISTINCT FROM p_request::text
 OR completed->>'run_id' IS DISTINCT FROM p_run::text
 OR completed->>'attempt' IS DISTINCT FROM p_attempt::text
 OR completed->>'head_sha' IS DISTINCT FROM p_head THEN
  RAISE EXCEPTION 'PERF completion identity unconfirmed';
 END IF;
 SELECT jsonb_build_object('request_id',r.request_id,'run_id',r.run_id,'attempt',r.attempt,
  'head_sha',r.head_sha,'report_id',r.report_id,'source_fingerprint',r.source_fingerprint,'detail_sha256',r.detail_sha256)
 INTO STRICT proof FROM public.perf_publication_receipt_v103 r
 WHERE r.request_id=p_request AND r.run_id=p_run AND r.attempt=p_attempt AND r.head_sha=p_head;
 RETURN completed || jsonb_build_object('publication_proof',proof);
END $proof$;
REVOKE ALL ON FUNCTION public.perf_complete_publication_v110(uuid,bigint,integer,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_complete_publication_v110(uuid,bigint,integer,text,timestamptz) TO service_role;
DO $acl$
DECLARE f regprocedure:='public.perf_complete_publication_v110(uuid,bigint,integer,text,timestamptz)'::regprocedure;
BEGIN
 IF has_function_privilege('anon',f,'EXECUTE') OR has_function_privilege('authenticated',f,'EXECUTE')
 OR EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'V110 proof ACL drift'; END IF;
END $acl$;
COMMIT;

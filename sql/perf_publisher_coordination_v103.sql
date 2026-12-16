-- Offline V103 coordination candidate; do not install in production.
BEGIN;
CREATE TABLE public.perf_publisher_claim_v103 (
 singleton boolean PRIMARY KEY CHECK(singleton),
 owner_run bigint CHECK(owner_run>0),
 owner_attempt integer CHECK(owner_attempt>0),
 owner_head text CHECK(owner_head ~ '^[0-9a-f]{40}$'),
 CHECK(num_nonnulls(owner_run,owner_attempt,owner_head) IN (0,3))
);
INSERT INTO public.perf_publisher_claim_v103 VALUES(true,NULL,NULL,NULL);
CREATE TABLE public.perf_publisher_history_v103 (
 run_id bigint NOT NULL CHECK(run_id>0), attempt integer NOT NULL CHECK(attempt>0),
 head_sha text NOT NULL CHECK(head_sha ~ '^[0-9a-f]{40}$'),
 claimed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt)
);
ALTER TABLE public.perf_publisher_claim_v103 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perf_publisher_history_v103 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_publisher_claim_v103,public.perf_publisher_history_v103 FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT,UPDATE ON public.perf_publisher_claim_v103 TO service_role;
GRANT SELECT,INSERT ON public.perf_publisher_history_v103 TO service_role;
CREATE FUNCTION public.perf_publisher_transition_v103(p_action text,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$
DECLARE v public.perf_publisher_claim_v103%ROWTYPE;
BEGIN
 IF p_run IS NULL OR p_run<=0 OR p_attempt IS NULL OR p_attempt<=0 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{40}$' THEN
  RAISE EXCEPTION 'invalid publisher identity';
 END IF;
 SELECT * INTO STRICT v FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF p_action='claim' THEN
  IF v.owner_run IS NOT NULL OR EXISTS(SELECT 1 FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND (attempt>=p_attempt OR head_sha<>p_head)) THEN RETURN false; END IF;
  INSERT INTO public.perf_publisher_history_v103(run_id,attempt,head_sha) VALUES(p_run,p_attempt,p_head);
  UPDATE public.perf_publisher_claim_v103 SET owner_run=p_run,owner_attempt=p_attempt,owner_head=p_head WHERE singleton;
  RETURN true;
 ELSIF p_action='release' THEN
  IF v.owner_run IS DISTINCT FROM p_run OR v.owner_attempt IS DISTINCT FROM p_attempt OR v.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
  UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL WHERE singleton;
  RETURN true;
 END IF;
 RAISE EXCEPTION 'invalid publisher action';
END $$;
REVOKE ALL ON FUNCTION public.perf_publisher_transition_v103(text,bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_publisher_transition_v103(text,bigint,integer,text) TO service_role;
DO $guard$
DECLARE t regclass; r text; f regprocedure:='public.perf_publisher_transition_v103(text,bigint,integer,text)'::regprocedure;
BEGIN
 FOREACH t IN ARRAY ARRAY['public.perf_publisher_claim_v103'::regclass,'public.perf_publisher_history_v103'::regclass] LOOP
  IF EXISTS(SELECT 1 FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=t AND a.grantee NOT IN(c.relowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'unexpected table ACL'; END IF;
  FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
   IF has_table_privilege(r,t,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_function_privilege(r,f,'EXECUTE') THEN RAISE EXCEPTION 'unexpected effective ACL'; END IF;
  END LOOP;
 END LOOP;
 IF EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN(p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'unexpected function ACL'; END IF;
 IF has_table_privilege('service_role','public.perf_publisher_history_v103','UPDATE,DELETE,TRUNCATE') THEN RAISE EXCEPTION 'history ACL drift'; END IF;
END $guard$;
COMMIT;

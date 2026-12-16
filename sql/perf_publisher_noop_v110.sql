-- Disabled candidate; requires V103 strict enforcement and V110 admission.
-- Only clean ordinary publisher exits may use this path. Service role remains trusted.
BEGIN;
DO $preflight$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.perf_report_control_v102'::regclass AND tgname='perf_guard_reservation_v110' AND tgenabled IN ('O','A'))
 OR NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_guard_parent_v103' AND tgenabled IN ('O','A'))
 OR has_table_privilege('service_role','public.perf_publisher_claim_v103','UPDATE') THEN RAISE EXCEPTION 'PERF strict admission required'; END IF;
END $preflight$;
CREATE TABLE public.perf_publisher_noop_events_v110 (
 run_id bigint NOT NULL, attempt integer NOT NULL, head_sha text NOT NULL,
 reason text NOT NULL CHECK(reason IN ('FRESH_SKIP','DIAGNOSTICS_ONLY')),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt),
 FOREIGN KEY(run_id,attempt) REFERENCES public.perf_publisher_history_v103(run_id,attempt)
);
ALTER TABLE public.perf_publisher_noop_events_v110 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_publisher_noop_events_v110 FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
CREATE FUNCTION public.perf_release_noop_v110(p_run bigint,p_attempt integer,p_head text,p_reason text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $noop$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE; parent jsonb;
BEGIN
 IF p_run IS NULL OR p_run<=0 OR p_attempt IS NULL OR p_attempt<=0 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{40}$'
 OR p_reason IS NULL OR p_reason NOT IN ('FRESH_SKIP','DIAGNOSTICS_ONLY') THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF v.state IN ('RESERVED','TRACKED') OR v.run_id IS NOT DISTINCT FROM p_run THEN RETURN false; END IF;
 IF EXISTS(SELECT 1 FROM public.perf_publication_receipt_v103 WHERE run_id=p_run AND attempt=p_attempt)
 OR EXISTS(SELECT 1 FROM public.perf_publisher_recovery_events_v103 WHERE run_id=p_run AND attempt=p_attempt)
 OR EXISTS(SELECT 1 FROM public.perf_report_events_v102 WHERE snapshot->>'run_id'=p_run::text AND snapshot->>'attempt'=p_attempt::text) THEN RETURN false; END IF;
 SELECT performance_attribution INTO STRICT parent FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF parent#>>'{perf_publication_v103,run_id}'=p_run::text AND parent#>>'{perf_publication_v103,attempt}'=p_attempt::text THEN RETURN false; END IF;
 INSERT INTO public.perf_publisher_noop_events_v110(run_id,attempt,head_sha,reason) VALUES(p_run,p_attempt,p_head,p_reason);
 UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL WHERE singleton;
 RETURN true;
END $noop$;
REVOKE ALL ON FUNCTION public.perf_release_noop_v110(bigint,integer,text,text) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
GRANT EXECUTE ON FUNCTION public.perf_release_noop_v110(bigint,integer,text,text) TO service_role;
DO $acl$
DECLARE r text; f regprocedure:='public.perf_release_noop_v110(bigint,integer,text,text)'::regprocedure;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','perf_recovery_observer_v103','service_role'] LOOP
  IF has_table_privilege(r,'public.perf_publisher_noop_events_v110','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
   OR (r<>'service_role' AND has_function_privilege(r,f,'EXECUTE')) THEN RAISE EXCEPTION 'PERF noop ACL drift'; END IF;
 END LOOP;
END $acl$;
COMMIT;

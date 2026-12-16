-- Separately reviewed recovery observer role must be provisioned, not created here.
-- This is not an automatic timeout unlock. Requires strict fencing migration.
BEGIN;
DO $preflight$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='perf_recovery_observer_v103' AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcanlogin)
 OR pg_has_role('service_role','perf_recovery_observer_v103','MEMBER')
 OR pg_has_role('anon','perf_recovery_observer_v103','MEMBER')
 OR pg_has_role('authenticated','perf_recovery_observer_v103','MEMBER')
 OR pg_has_role('perf_recovery_observer_v103','service_role','MEMBER') THEN RAISE EXCEPTION 'PERF recovery role isolation required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_guard_parent_v103' AND tgenabled IN ('O','A') AND NOT tgisinternal) THEN RAISE EXCEPTION 'PERF recovery requires publisher fence'; END IF;
END $preflight$;
CREATE TABLE public.perf_publisher_recovery_events_v103 (
 run_id bigint NOT NULL, attempt integer NOT NULL, head_sha text NOT NULL,
 terminal_status text NOT NULL CHECK(terminal_status IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure')),
 terminal_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(run_id,attempt),
 FOREIGN KEY(run_id,attempt) REFERENCES public.perf_publisher_history_v103(run_id,attempt)
);
ALTER TABLE public.perf_publisher_recovery_events_v103 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_publisher_recovery_events_v103 FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
CREATE FUNCTION public.perf_recover_publisher_v103(p_run bigint,p_attempt integer,p_head text,p_terminal text,p_terminal_at timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $recovery$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; claimed timestamptz;
BEGIN
 IF p_run IS NULL OR p_attempt IS NULL OR p_head IS NULL OR p_terminal IS NULL
 OR p_terminal NOT IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure')
 OR p_terminal_at IS NULL OR NOT isfinite(p_terminal_at) OR p_terminal_at>clock_timestamp()+interval '5 seconds' THEN RETURN false; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_guard_parent_v103' AND tgenabled IN ('O','A') AND NOT tgisinternal) THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head THEN RETURN false; END IF;
 SELECT claimed_at INTO STRICT claimed FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF p_terminal_at<claimed THEN RETURN false; END IF;
 INSERT INTO public.perf_publisher_recovery_events_v103(run_id,attempt,head_sha,terminal_status,terminal_at) VALUES(p_run,p_attempt,p_head,p_terminal,p_terminal_at);
 UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL WHERE singleton;
 RETURN true;
END $recovery$;
REVOKE ALL ON FUNCTION public.perf_recover_publisher_v103(bigint,integer,text,text,timestamptz) FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103;
GRANT EXECUTE ON FUNCTION public.perf_recover_publisher_v103(bigint,integer,text,text,timestamptz) TO perf_recovery_observer_v103;
DO $acl$
DECLARE f regprocedure:='public.perf_recover_publisher_v103(bigint,integer,text,text,timestamptz)'::regprocedure; r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
  IF has_function_privilege(r,f,'EXECUTE') OR has_table_privilege(r,'public.perf_publisher_recovery_events_v103','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') THEN RAISE EXCEPTION 'PERF recovery ACL drift'; END IF;
 END LOOP;
 IF has_table_privilege('perf_recovery_observer_v103','public.perf_publisher_recovery_events_v103','INSERT,UPDATE,DELETE,TRUNCATE') OR NOT has_function_privilege('perf_recovery_observer_v103',f,'EXECUTE') THEN RAISE EXCEPTION 'PERF recovery observer ACL drift'; END IF;
END $acl$;
COMMIT;

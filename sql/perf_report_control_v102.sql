-- PERF V102 fresh-install candidate. No live installation authorization.
BEGIN;
DO $guard$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname IN ('perf_report_control_v100','perf_report_control_v102','perf_report_events_v102'))
 OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname IN ('perf_report_transition_v100','perf_report_transition_v102')) THEN
  RAISE EXCEPTION 'PERF existing objects: reviewed migration required';
 END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='service_role' AND rolbypassrls AND NOT rolsuper)
 OR NOT has_schema_privilege('service_role','public','USAGE') THEN RAISE EXCEPTION 'PERF service role drift'; END IF;
END $guard$;
CREATE TABLE public.perf_report_control_v102 (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 state text NOT NULL CHECK(state IN ('IDLE','RESERVED','TRACKED','COMPLETED','REJECTED')),
 request_id uuid, reserved_at timestamptz, run_id bigint CHECK(run_id>0),
 attempt integer CHECK(attempt>0), head_sha text CHECK(head_sha ~ '^[0-9a-f]{40}$'),
 observed_at timestamptz, outcome text CHECK(outcome IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure')),
 finished_at timestamptz, rejection integer CHECK(rejection IN (401,403,404)),
 CHECK(
 (state='IDLE' AND request_id IS NULL AND reserved_at IS NULL AND run_id IS NULL AND attempt IS NULL AND head_sha IS NULL AND observed_at IS NULL AND outcome IS NULL AND finished_at IS NULL AND rejection IS NULL)
 OR (state='RESERVED' AND request_id IS NOT NULL AND reserved_at IS NOT NULL AND run_id IS NULL AND attempt IS NULL AND head_sha IS NULL AND observed_at IS NULL AND outcome IS NULL AND finished_at IS NULL AND rejection IS NULL)
 OR (state='TRACKED' AND request_id IS NOT NULL AND reserved_at IS NOT NULL AND run_id IS NOT NULL AND attempt IS NOT NULL AND head_sha IS NOT NULL AND observed_at IS NOT NULL AND outcome IS NULL AND finished_at IS NULL AND rejection IS NULL)
 OR (state='COMPLETED' AND request_id IS NOT NULL AND reserved_at IS NOT NULL AND run_id IS NOT NULL AND attempt IS NOT NULL AND head_sha IS NOT NULL AND observed_at IS NOT NULL AND outcome IS NOT NULL AND finished_at IS NOT NULL AND rejection IS NULL)
 OR (state='REJECTED' AND request_id IS NOT NULL AND reserved_at IS NOT NULL AND run_id IS NULL AND attempt IS NULL AND head_sha IS NULL AND observed_at IS NULL AND outcome IS NULL AND finished_at IS NOT NULL AND rejection IS NOT NULL))
);
CREATE TABLE public.perf_report_events_v102 (
 request_id uuid NOT NULL, revision bigint NOT NULL CHECK(revision>0),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 transition text NOT NULL CHECK(transition IN ('reserve','observe','reject')),
 snapshot jsonb NOT NULL,
 PRIMARY KEY(request_id,revision)
);
INSERT INTO public.perf_report_control_v102(singleton,state) VALUES(true,'IDLE');
ALTER TABLE public.perf_report_control_v102 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perf_report_events_v102 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_report_control_v102,public.perf_report_events_v102 FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT,UPDATE ON public.perf_report_control_v102 TO service_role;
GRANT SELECT,INSERT ON public.perf_report_events_v102 TO service_role;
CREATE FUNCTION public.perf_report_transition_v102(p_action text,p_request uuid DEFAULT NULL,p_run bigint DEFAULT NULL,p_attempt integer DEFAULT NULL,p_head text DEFAULT NULL,p_observed timestamptz DEFAULT NULL,p_outcome text DEFAULT NULL,p_rejection integer DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$
DECLARE v public.perf_report_control_v102%ROWTYPE; admitted boolean:=false; changed boolean:=false;
BEGIN
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF p_action='get' AND num_nonnulls(p_request,p_run,p_attempt,p_head,p_observed,p_outcome,p_rejection)=0 THEN NULL;
 ELSIF p_action='reserve' AND p_request IS NOT NULL AND num_nonnulls(p_run,p_attempt,p_head,p_observed,p_outcome,p_rejection)=0 THEN
  IF (v.state='IDLE' OR (v.state IN ('COMPLETED','REJECTED') AND v.finished_at<=clock_timestamp()-interval '10 minutes'))
  AND NOT EXISTS(SELECT 1 FROM public.perf_report_events_v102 WHERE request_id=p_request) THEN
   UPDATE public.perf_report_control_v102 SET state='RESERVED',request_id=p_request,reserved_at=clock_timestamp(),run_id=NULL,attempt=NULL,head_sha=NULL,observed_at=NULL,outcome=NULL,finished_at=NULL,rejection=NULL WHERE singleton RETURNING * INTO v;
   admitted:=true; changed:=true;
  END IF;
 ELSIF p_action='reject' AND p_request IS NOT NULL AND p_rejection IN (401,403,404) AND num_nonnulls(p_run,p_attempt,p_head,p_observed,p_outcome)=0 THEN
  IF v.state<>'RESERVED' OR v.request_id IS DISTINCT FROM p_request THEN RAISE EXCEPTION 'PERF rejection CAS'; END IF;
  UPDATE public.perf_report_control_v102 SET state='REJECTED',rejection=p_rejection,finished_at=clock_timestamp() WHERE singleton RETURNING * INTO v;
  changed:=true;
 ELSIF p_action='observe' AND p_request IS NOT NULL AND p_run>0 AND p_attempt>0 AND p_head ~ '^[0-9a-f]{40}$' AND p_observed IS NOT NULL AND p_rejection IS NULL THEN
  IF v.request_id IS DISTINCT FROM p_request OR v.state NOT IN ('RESERVED','TRACKED','COMPLETED')
  OR (v.run_id IS NOT NULL AND (v.run_id<>p_run OR v.head_sha<>p_head OR p_attempt<v.attempt))
  OR p_observed<v.reserved_at-interval '5 seconds' OR p_observed>clock_timestamp()+interval '5 seconds'
  OR (v.observed_at IS NOT NULL AND p_observed<v.observed_at)
  OR (v.state='COMPLETED' AND p_attempt=v.attempt AND v.outcome IS DISTINCT FROM p_outcome) THEN RAISE EXCEPTION 'PERF observation CAS'; END IF;
  IF v.attempt IS DISTINCT FROM p_attempt OR v.observed_at IS DISTINCT FROM p_observed OR v.outcome IS DISTINCT FROM p_outcome OR v.state='RESERVED' THEN
   UPDATE public.perf_report_control_v102 SET state=CASE WHEN p_outcome IS NULL THEN 'TRACKED' ELSE 'COMPLETED' END,
    run_id=p_run,attempt=p_attempt,head_sha=p_head,observed_at=p_observed,outcome=p_outcome,
    finished_at=CASE WHEN p_outcome IS NULL THEN NULL ELSE p_observed END WHERE singleton RETURNING * INTO v;
   changed:=true;
  END IF;
 ELSE RAISE EXCEPTION 'PERF invalid transition';
 END IF;
 IF changed THEN
  INSERT INTO public.perf_report_events_v102(request_id,revision,transition,snapshot)
  VALUES(v.request_id,(SELECT coalesce(max(revision),0)+1 FROM public.perf_report_events_v102 WHERE request_id=v.request_id),p_action,to_jsonb(v));
 END IF;
 RETURN to_jsonb(v)||jsonb_build_object('admitted',admitted);
END $$;
REVOKE ALL ON FUNCTION public.perf_report_transition_v102(text,uuid,bigint,integer,text,timestamptz,text,integer) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_report_transition_v102(text,uuid,bigint,integer,text,timestamptz,text,integer) TO service_role;
DO $verify$
DECLARE obj regclass; f regprocedure:='public.perf_report_transition_v102(text,uuid,bigint,integer,text,timestamptz,text,integer)'::regprocedure; role_name text;
BEGIN
 FOREACH obj IN ARRAY ARRAY['public.perf_report_control_v102'::regclass,'public.perf_report_events_v102'::regclass] LOOP
  IF NOT EXISTS(SELECT 1 FROM pg_class WHERE oid=obj AND relrowsecurity AND relowner=(SELECT oid FROM pg_roles WHERE rolname=current_user))
  OR EXISTS(SELECT 1 FROM pg_policy WHERE polrelid=obj)
  OR EXISTS(SELECT 1 FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj AND a.grantee NOT IN (c.relowner,(SELECT oid FROM pg_roles WHERE rolname='service_role'))) THEN RAISE EXCEPTION 'PERF table ACL drift'; END IF;
  FOREACH role_name IN ARRAY ARRAY['anon','authenticated'] LOOP
   IF has_table_privilege(role_name,obj,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_function_privilege(role_name,f,'EXECUTE') THEN RAISE EXCEPTION 'PERF effective ACL drift'; END IF;
  END LOOP;
 END LOOP;
 IF EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=f AND a.grantee NOT IN (p.proowner,(SELECT oid FROM pg_roles WHERE rolname='service_role')))
 OR NOT has_function_privilege('service_role',f,'EXECUTE') OR NOT has_table_privilege('service_role','public.perf_report_control_v102','SELECT') OR NOT has_table_privilege('service_role','public.perf_report_control_v102','UPDATE')
 OR NOT has_table_privilege('service_role','public.perf_report_events_v102','INSERT') OR NOT has_table_privilege('service_role','public.perf_report_events_v102','SELECT')
 OR has_table_privilege('service_role','public.perf_report_events_v102','UPDATE,DELETE,TRUNCATE')
 OR (SELECT count(*) FROM public.perf_report_control_v102)<>1 THEN RAISE EXCEPTION 'PERF effective service ACL drift'; END IF;
END $verify$;
COMMIT;

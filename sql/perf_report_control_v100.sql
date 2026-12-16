-- Proposed PERF report dispatch gate. Install only after separate owner approval.
BEGIN;
CREATE TABLE IF NOT EXISTS public.perf_report_control_v100 (
  singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
  state text NOT NULL CHECK(state IN ('IDLE','RESERVED','TRACKED','COMPLETED')),
  request_id uuid,
  run_id bigint CHECK(run_id > 0),
  outcome text CHECK(outcome IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure')),
  finished_at timestamptz,
  CHECK((state='IDLE' AND request_id IS NULL AND run_id IS NULL AND outcome IS NULL AND finished_at IS NULL)
    OR (state='RESERVED' AND request_id IS NOT NULL AND run_id IS NULL AND outcome IS NULL AND finished_at IS NULL)
    OR (state='TRACKED' AND request_id IS NOT NULL AND run_id IS NOT NULL AND outcome IS NULL AND finished_at IS NULL)
    OR (state='COMPLETED' AND request_id IS NOT NULL AND run_id IS NOT NULL AND outcome IS NOT NULL AND finished_at IS NOT NULL))
);
INSERT INTO public.perf_report_control_v100(singleton,state) VALUES(true,'IDLE') ON CONFLICT DO NOTHING;
ALTER TABLE public.perf_report_control_v100 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_report_control_v100 FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT,UPDATE ON public.perf_report_control_v100 TO service_role;
CREATE OR REPLACE FUNCTION public.perf_report_transition_v100(p_action text,p_request uuid DEFAULT NULL,p_run bigint DEFAULT NULL,p_outcome text DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$
DECLARE v public.perf_report_control_v100%ROWTYPE; admitted boolean:=false;
BEGIN
  SELECT * INTO STRICT v FROM public.perf_report_control_v100 WHERE singleton FOR UPDATE;
  IF p_action='reserve' AND p_request IS NOT NULL AND p_run IS NULL AND p_outcome IS NULL THEN
    IF v.state='IDLE' OR (v.state='COMPLETED' AND v.finished_at <= clock_timestamp()-interval '10 minutes') THEN
      UPDATE public.perf_report_control_v100 SET state='RESERVED',request_id=p_request,run_id=NULL,outcome=NULL,finished_at=NULL WHERE singleton RETURNING * INTO v;
      admitted:=true;
    END IF;
  ELSIF p_action='track' AND p_request IS NOT NULL AND p_run>0 AND p_outcome IS NULL THEN
    IF v.state<>'RESERVED' OR v.request_id IS DISTINCT FROM p_request THEN RAISE EXCEPTION 'claim mismatch'; END IF;
    UPDATE public.perf_report_control_v100 SET state='TRACKED',run_id=p_run WHERE singleton RETURNING * INTO v;
  ELSIF p_action='finish' AND p_request IS NOT NULL AND p_run>0 AND p_outcome IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure') THEN
    IF v.request_id IS DISTINCT FROM p_request OR v.run_id IS DISTINCT FROM p_run OR v.state NOT IN ('TRACKED','COMPLETED') THEN RAISE EXCEPTION 'run mismatch'; END IF;
    IF v.state='TRACKED' THEN
      UPDATE public.perf_report_control_v100 SET state='COMPLETED',outcome=p_outcome,finished_at=clock_timestamp() WHERE singleton RETURNING * INTO v;
    ELSIF v.outcome IS DISTINCT FROM p_outcome THEN RAISE EXCEPTION 'outcome mismatch'; END IF;
  ELSIF p_action IS DISTINCT FROM 'get' OR p_request IS NOT NULL OR p_run IS NOT NULL OR p_outcome IS NOT NULL THEN
    RAISE EXCEPTION 'invalid transition';
  END IF;
  RETURN jsonb_build_object('state',v.state,'request_id',v.request_id,'run_id',v.run_id,'outcome',v.outcome,'admitted',admitted);
END $$;
REVOKE ALL ON FUNCTION public.perf_report_transition_v100(text,uuid,bigint,text) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.perf_report_transition_v100(text,uuid,bigint,text) TO service_role;
COMMIT;

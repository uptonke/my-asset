-- V112 reconciliation candidate: explicit two-role retirement, never automatic timeout unlock.
BEGIN;
DO $preflight$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='perf_reconcile_approver_v112' AND NOT rolcanlogin AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication)
 OR pg_has_role('perf_recovery_observer_v103','perf_reconcile_approver_v112','MEMBER')
 OR pg_has_role('perf_reconcile_approver_v112','perf_recovery_observer_v103','MEMBER')
 OR pg_has_role('service_role','perf_reconcile_approver_v112','MEMBER')
 OR pg_has_role('anon','perf_reconcile_approver_v112','MEMBER')
 OR pg_has_role('authenticated','perf_reconcile_approver_v112','MEMBER')
 OR pg_has_role('perf_reconcile_approver_v112','service_role','MEMBER')
 OR pg_has_role('perf_reconcile_approver_v112','authenticated','MEMBER')
 OR has_table_privilege('perf_reconcile_approver_v112','public.portfolio_db','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
 OR to_regclass('public.perf_publication_commits_v111') IS NULL
 OR NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.perf_report_control_v102'::regclass AND tgname='perf_guard_reservation_v110' AND tgenabled IN ('O','A')) THEN RAISE EXCEPTION 'PERF reconciliation prerequisites'; END IF;
END $preflight$;
CREATE TABLE public.perf_reconcile_proposals_v112(
 proposal_id uuid PRIMARY KEY, request_id uuid NOT NULL, kind text NOT NULL CHECK(kind IN ('RETIRE_UNOBSERVED','CLOSE_TERMINAL_NO_CLAIM')),
 evidence_sha256 text NOT NULL CHECK(evidence_sha256 ~ '^[0-9a-f]{64}$'),
 snapshot jsonb NOT NULL, terminal_status text, terminal_at timestamptz,
 proposed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE public.perf_reconcile_resolutions_v112(
 request_id uuid PRIMARY KEY, proposal_id uuid NOT NULL UNIQUE REFERENCES public.perf_reconcile_proposals_v112(proposal_id),
 resolution text NOT NULL CHECK(resolution IN ('RETIRED_UNOBSERVED','TERMINAL_RECORDED','TERMINAL_PUBLICATION_UNCONFIRMED')),
 resolved_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE public.perf_reconcile_proposals_v112 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perf_reconcile_resolutions_v112 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.perf_reconcile_proposals_v112,public.perf_reconcile_resolutions_v112 FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
CREATE FUNCTION public.perf_propose_reconcile_v112(p_proposal uuid,p_request uuid,p_kind text,p_evidence text,p_run bigint,p_attempt integer,p_head text,p_terminal text,p_terminal_at timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $proposal$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE;
BEGIN
 IF p_proposal IS NULL OR p_request IS NULL OR coalesce(p_evidence,'') !~ '^[0-9a-f]{64}$' OR p_kind IS NULL THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NOT NULL OR v.request_id IS DISTINCT FROM p_request OR EXISTS(SELECT 1 FROM public.perf_reconcile_resolutions_v112 WHERE request_id=p_request) THEN RETURN false; END IF;
 IF p_kind='RETIRE_UNOBSERVED' THEN
  -- Zero observed runs is not proof of nonacceptance. Retirement revokes the request identity.
  IF v.state<>'RESERVED' OR num_nonnulls(p_run,p_attempt,p_head,p_terminal,p_terminal_at)<>0
   OR v.reserved_at>clock_timestamp()-interval '10 minutes'
   OR EXISTS(SELECT 1 FROM public.perf_report_events_v102 WHERE request_id=p_request AND transition<>'reserve') THEN RETURN false; END IF;
 ELSIF p_kind='CLOSE_TERMINAL_NO_CLAIM' THEN
  IF v.state<>'TRACKED' OR v.run_id IS DISTINCT FROM p_run OR v.attempt IS DISTINCT FROM p_attempt OR v.head_sha IS DISTINCT FROM p_head
   OR p_terminal IS NULL OR p_terminal NOT IN ('success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure')
   OR p_terminal_at IS NULL OR NOT isfinite(p_terminal_at) OR p_terminal_at<v.observed_at OR p_terminal_at>clock_timestamp()+interval '5 seconds' THEN RETURN false; END IF;
 ELSE RETURN false; END IF;
 INSERT INTO public.perf_reconcile_proposals_v112(proposal_id,request_id,kind,evidence_sha256,snapshot,terminal_status,terminal_at)
 VALUES(p_proposal,p_request,p_kind,p_evidence,to_jsonb(v),p_terminal,p_terminal_at) ON CONFLICT DO NOTHING;
 RETURN FOUND;
END $proposal$;
CREATE FUNCTION public.perf_approve_reconcile_v112(p_proposal uuid,p_request uuid,p_evidence text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $approval$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE; p public.perf_reconcile_proposals_v112%ROWTYPE; result text;
BEGIN
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 SELECT * INTO p FROM public.perf_reconcile_proposals_v112 WHERE proposal_id=p_proposal AND request_id=p_request AND evidence_sha256=p_evidence;
 IF NOT FOUND OR c.owner_run IS NOT NULL OR v.request_id IS DISTINCT FROM p_request OR to_jsonb(v) IS DISTINCT FROM p.snapshot
 OR p.proposed_at<clock_timestamp()-interval '10 minutes' OR EXISTS(SELECT 1 FROM public.perf_reconcile_resolutions_v112 WHERE request_id=p_request) THEN RETURN false; END IF;
 IF p.kind='CLOSE_TERMINAL_NO_CLAIM' AND p.terminal_status='success' THEN
  PERFORM 1 FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 END IF;
 IF p.kind='CLOSE_TERMINAL_NO_CLAIM' AND p.terminal_status<>'success' THEN
  PERFORM public.perf_report_transition_v102('observe',v.request_id,v.run_id,v.attempt,v.head_sha,p.terminal_at,p.terminal_status,NULL);
  result:='TERMINAL_RECORDED';
 ELSIF p.kind='CLOSE_TERMINAL_NO_CLAIM' AND public.perf_verify_publication_v103(v.request_id,v.run_id,v.attempt,v.head_sha) IS TRUE
  AND (public.perf_publication_state_v111(v.run_id,v.attempt,v.head_sha)->>'state')='VERIFIED'
  AND (public.perf_publication_state_v111(v.run_id,v.attempt,v.head_sha)->>'current_parent_matches')='true' THEN
  PERFORM public.perf_complete_publication_v110(v.request_id,v.run_id,v.attempt,v.head_sha,p.terminal_at);
  result:='TERMINAL_RECORDED';
 ELSE
  -- Do not fabricate HTTP rejection or success, or remove evidence. Explicitly retire identity.
  result:=CASE WHEN p.kind='RETIRE_UNOBSERVED' THEN 'RETIRED_UNOBSERVED' ELSE 'TERMINAL_PUBLICATION_UNCONFIRMED' END;
  UPDATE public.perf_report_control_v102 SET state='IDLE',request_id=NULL,reserved_at=NULL,run_id=NULL,attempt=NULL,head_sha=NULL,observed_at=NULL,outcome=NULL,finished_at=NULL,rejection=NULL WHERE singleton;
 END IF;
 INSERT INTO public.perf_reconcile_resolutions_v112(request_id,proposal_id,resolution) VALUES(p_request,p_proposal,result);
 RETURN true;
END $approval$;
-- Retired request UUID is permanently in the original reserve journal, so reserve/claim/observe cannot reuse it.
-- Preserve cooldown after explicit retirement, even when controller returns to IDLE.
CREATE FUNCTION public.perf_reconcile_cooldown_v112() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $cooldown$
BEGIN
 IF NEW.state='RESERVED' AND (OLD.state IS DISTINCT FROM NEW.state OR OLD.request_id IS DISTINCT FROM NEW.request_id)
 AND EXISTS(SELECT 1 FROM public.perf_reconcile_resolutions_v112 WHERE resolved_at>clock_timestamp()-interval '10 minutes') THEN
  RAISE EXCEPTION 'PERF reconciliation cooldown';
 END IF;
 RETURN NEW;
END $cooldown$;
CREATE TRIGGER perf_reconcile_cooldown_v112 BEFORE UPDATE ON public.perf_report_control_v102 FOR EACH ROW EXECUTE FUNCTION public.perf_reconcile_cooldown_v112();
REVOKE ALL ON FUNCTION public.perf_propose_reconcile_v112(uuid,uuid,text,text,bigint,integer,text,text,timestamptz),public.perf_approve_reconcile_v112(uuid,uuid,text),public.perf_reconcile_cooldown_v112() FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_propose_reconcile_v112(uuid,uuid,text,text,bigint,integer,text,text,timestamptz) TO perf_recovery_observer_v103;
GRANT EXECUTE ON FUNCTION public.perf_approve_reconcile_v112(uuid,uuid,text) TO perf_reconcile_approver_v112;
DO $acl$
DECLARE r text; t regclass;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role','perf_recovery_observer_v103','perf_reconcile_approver_v112','perf_publication_writer_v111','perf_publication_verifier_v111'] LOOP
  FOREACH t IN ARRAY ARRAY['public.perf_reconcile_proposals_v112'::regclass,'public.perf_reconcile_resolutions_v112'::regclass] LOOP
   IF has_table_privilege(r,t,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES') THEN RAISE EXCEPTION 'PERF reconciliation journal ACL'; END IF;
  END LOOP;
  IF (r<>'perf_recovery_observer_v103' AND has_function_privilege(r,'public.perf_propose_reconcile_v112(uuid,uuid,text,text,bigint,integer,text,text,timestamptz)','EXECUTE'))
  OR (r<>'perf_reconcile_approver_v112' AND has_function_privilege(r,'public.perf_approve_reconcile_v112(uuid,uuid,text)','EXECUTE')) THEN RAISE EXCEPTION 'PERF reconciliation RPC ACL'; END IF;
 END LOOP;
END $acl$;
COMMIT;

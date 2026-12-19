-- V115 targeted disabled candidate, installed only with the full frozen V113 stack.
BEGIN;
CREATE FUNCTION public.perf_pending_verification_v115()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $pending$
 SELECT jsonb_build_object('run_id',j.run_id,'attempt',j.attempt,'head_sha',j.head_sha)
 FROM public.perf_publisher_claim_v103 c
 JOIN public.perf_publication_commits_v111 j ON j.run_id=c.owner_run AND j.attempt=c.owner_attempt AND j.head_sha=c.owner_head
 WHERE c.singleton AND NOT EXISTS(SELECT 1 FROM public.perf_publication_readbacks_v111 b WHERE b.run_id=j.run_id AND b.attempt=j.attempt);
$pending$;
REVOKE ALL ON FUNCTION public.perf_pending_verification_v115() FROM PUBLIC,anon,authenticated,service_role,perf_recovery_observer_v103,perf_reconcile_approver_v112,perf_publication_writer_v111,perf_publication_verifier_v111;
GRANT EXECUTE ON FUNCTION public.perf_pending_verification_v115() TO perf_publication_verifier_v111;
CREATE OR REPLACE FUNCTION public.perf_verify_publication_v103(p_request uuid,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(
  SELECT 1 FROM public.perf_publication_receipt_v103 r
  JOIN public.perf_report_control_v102 c ON c.singleton AND c.request_id=r.request_id
  JOIN public.portfolio_db p ON p.id=1
  JOIN public.perf_publication_commits_v111 j ON j.run_id=r.run_id AND j.attempt=r.attempt
   AND j.head_sha=r.head_sha AND j.request_id=r.request_id AND j.report_id=r.report_id
   AND j.detail_sha256=r.detail_sha256
  JOIN public.perf_publication_readbacks_v111 b ON b.run_id=j.run_id AND b.attempt=j.attempt
  WHERE r.request_id=p_request AND r.run_id=p_run AND r.attempt=p_attempt AND r.head_sha=p_head
   AND c.run_id=r.run_id AND c.attempt=r.attempt AND c.head_sha=r.head_sha
   AND c.state IN ('TRACKED','COMPLETED')
   AND encode(sha256(convert_to(p.performance_attribution::text,'UTF8')),'hex')=j.parent_sha256
   AND encode(sha256(convert_to(jsonb_build_array(p.ledger_data::jsonb,p.history_data::jsonb,p.attribution_benchmark_policy)::text,'UTF8')),'hex')=j.source_sha256
   AND attribution_detail_private.assemble_chunks_v133(1,j.report_id,(p.performance_attribution#>>'{financial_econometrics,part_count}')::integer,(p.performance_attribution#>>'{financial_econometrics,detail_bytes}')::integer,j.detail_sha256) IS NOT NULL
   AND p.performance_attribution->'perf_publication_v103'=jsonb_build_object('run_id',r.run_id,'attempt',r.attempt,'head_sha',r.head_sha,'request_id',r.request_id)
   AND p.performance_attribution->>'report_id'=r.report_id::text
   AND p.performance_attribution->>'commit_sha'=r.head_sha
   AND p.performance_attribution#>>'{production_diagnostics,source_fingerprint}'=r.source_fingerprint
   AND p.performance_attribution#>>'{financial_econometrics,report_id}'=r.report_id::text
   AND p.performance_attribution#>>'{financial_econometrics,detail_sha256}'=r.detail_sha256
 );
$$;
-- The transition trigger must use the same strict check as historical reads.
CREATE OR REPLACE FUNCTION public.perf_guard_success_v103() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $success_guard$
BEGIN
 IF NEW.state<>'COMPLETED' OR NEW.outcome IS DISTINCT FROM 'success' THEN RETURN NEW; END IF;
 PERFORM 1 FROM public.portfolio_db WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR public.perf_verify_publication_v103(NEW.request_id,NEW.run_id,NEW.attempt,NEW.head_sha) IS DISTINCT FROM true THEN
  RAISE EXCEPTION 'PERF success requires exact verified current report';
 END IF;
 RETURN NEW;
END $success_guard$;
CREATE OR REPLACE FUNCTION public.perf_recover_publisher_v110(p_run bigint,p_attempt integer,p_head text,p_terminal text,p_terminal_at timestamptz)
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
 -- A successful ordinary commit that remains current belongs to the verifier.
 -- Recovery cannot discard its only verification entry point.
 IF p_terminal='success' AND EXISTS (
  SELECT 1 FROM public.perf_publication_commits_v111 j
  WHERE j.run_id=p_run AND j.attempt=p_attempt AND j.head_sha=p_head AND j.request_id IS NULL
   AND NOT EXISTS(SELECT 1 FROM public.perf_publication_readbacks_v111 b WHERE b.run_id=j.run_id AND b.attempt=j.attempt)
 ) THEN
  PERFORM 1 FROM public.portfolio_db WHERE id=1 FOR UPDATE;
  IF (public.perf_publication_state_v111(p_run,p_attempt,p_head)->>'current_parent_matches')='true' THEN RETURN false; END IF;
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
CREATE OR REPLACE FUNCTION public.perf_publication_state_v111(p_run bigint,p_attempt integer,p_head text)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $state$
DECLARE j public.perf_publication_commits_v111%ROWTYPE; checked boolean; current_parent boolean;
BEGIN
 SELECT * INTO j FROM public.perf_publication_commits_v111 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head;
 IF NOT FOUND THEN RETURN jsonb_build_object('state','NO_COMMIT','current_parent_matches',false); END IF;
 SELECT EXISTS(SELECT 1 FROM public.perf_publication_readbacks_v111 WHERE run_id=p_run AND attempt=p_attempt) INTO checked;
 SELECT EXISTS(SELECT 1 FROM public.portfolio_db WHERE id=1
 AND encode(sha256(convert_to(performance_attribution::text,'UTF8')),'hex')=j.parent_sha256
 AND encode(sha256(convert_to(jsonb_build_array(ledger_data::jsonb,history_data::jsonb,attribution_benchmark_policy)::text,'UTF8')),'hex')=j.source_sha256) INTO current_parent;
 RETURN jsonb_build_object('state',CASE WHEN checked THEN 'VERIFIED' WHEN EXISTS(SELECT 1 FROM public.perf_publisher_recovery_events_v103 e WHERE e.run_id=j.run_id AND e.attempt=j.attempt AND e.head_sha=j.head_sha) THEN 'TERMINAL_UNVERIFIED' ELSE 'COMMITTED_UNVERIFIED' END,'current_parent_matches',current_parent);
END $state$;
COMMIT;

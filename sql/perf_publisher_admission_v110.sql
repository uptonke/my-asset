-- V110 admission candidate; install only after V103 strict fencing/recovery review.
BEGIN;
DO $preflight$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid='public.portfolio_db'::regclass AND tgname='perf_guard_parent_v103' AND tgenabled IN ('O','A'))
 OR has_table_privilege('service_role','public.perf_publisher_claim_v103','UPDATE')
 OR has_table_privilege('service_role','public.perf_report_control_v102','UPDATE') THEN
  RAISE EXCEPTION 'PERF strict fence required';
 END IF;
END $preflight$;
-- Legacy reserve is fenced too. Control row is already locked: NOWAIT avoids lock inversion.
CREATE FUNCTION public.perf_guard_reservation_v110() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $reserve$
DECLARE current_run bigint;
BEGIN
 IF NEW.state='RESERVED' AND (OLD.state IS DISTINCT FROM NEW.state OR OLD.request_id IS DISTINCT FROM NEW.request_id) THEN
  SELECT owner_run INTO STRICT current_run FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE NOWAIT;
  IF current_run IS NOT NULL THEN RAISE EXCEPTION 'PERF publisher already active'; END IF;
 END IF;
 RETURN NEW;
END $reserve$;
REVOKE ALL ON FUNCTION public.perf_guard_reservation_v110() FROM PUBLIC,anon,authenticated,service_role;
CREATE TRIGGER perf_guard_reservation_v110 BEFORE UPDATE ON public.perf_report_control_v102
FOR EACH ROW EXECUTE FUNCTION public.perf_guard_reservation_v110();
-- Ordinary publisher cannot acquire during an outstanding controller reservation.
CREATE OR REPLACE FUNCTION public.perf_publisher_transition_v103(p_action text,p_run bigint,p_attempt integer,p_head text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $claim$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; control_state text;
BEGIN
 IF p_run IS NULL OR p_run<=0 OR p_attempt IS NULL OR p_attempt<=0 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{40}$' THEN RAISE EXCEPTION 'invalid publisher identity'; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 IF p_action='claim' THEN
  SELECT state INTO STRICT control_state FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
  IF control_state IN ('RESERVED','TRACKED') OR c.owner_run IS NOT NULL OR EXISTS(SELECT 1 FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND (attempt>=p_attempt OR head_sha<>p_head)) THEN RETURN false; END IF;
  INSERT INTO public.perf_publisher_history_v103(run_id,attempt,head_sha) VALUES(p_run,p_attempt,p_head);
  UPDATE public.perf_publisher_claim_v103 SET owner_run=p_run,owner_attempt=p_attempt,owner_head=p_head WHERE singleton;
  RETURN true;
 ELSIF p_action='release' THEN
  IF c.owner_run IS DISTINCT FROM p_run OR c.owner_attempt IS DISTINCT FROM p_attempt OR c.owner_head IS DISTINCT FROM p_head
   OR NOT EXISTS(SELECT 1 FROM public.perf_publication_receipt_v103 WHERE run_id=p_run AND attempt=p_attempt AND head_sha=p_head) THEN RETURN false; END IF;
  UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL WHERE singleton;
  RETURN true;
 END IF;
 RAISE EXCEPTION 'invalid publisher action';
END $claim$;
-- Only the authenticated runner adapter may submit this observation; DB role remains trusted.
-- Atomically attach a RESERVED request to the actual run, then claim. A later gateway
-- observation is idempotent or refused by V102 CAS; there is no redispatch.
CREATE FUNCTION public.perf_claim_controller_v110(p_request uuid,p_run bigint,p_attempt integer,p_head text,p_created timestamptz,p_observed timestamptz)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $controller$
DECLARE c public.perf_publisher_claim_v103%ROWTYPE; v public.perf_report_control_v102%ROWTYPE;
BEGIN
 IF p_request IS NULL OR p_run IS NULL OR p_run<=0 OR p_attempt IS NULL OR p_attempt<=0 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{40}$'
 OR p_created IS NULL OR p_observed IS NULL OR NOT isfinite(p_created) OR NOT isfinite(p_observed)
 OR p_observed<p_created OR p_observed>clock_timestamp()+interval '5 seconds' THEN RETURN false; END IF;
 SELECT * INTO STRICT c FROM public.perf_publisher_claim_v103 WHERE singleton FOR UPDATE;
 SELECT * INTO STRICT v FROM public.perf_report_control_v102 WHERE singleton FOR UPDATE;
 IF c.owner_run IS NOT NULL OR v.request_id IS DISTINCT FROM p_request OR v.state NOT IN ('RESERVED','TRACKED')
 OR p_created<v.reserved_at-interval '5 seconds'
 OR EXISTS(SELECT 1 FROM public.perf_publisher_history_v103 WHERE run_id=p_run AND (attempt>=p_attempt OR head_sha<>p_head)) THEN RETURN false; END IF;
 IF v.state='RESERVED' THEN
  PERFORM public.perf_report_transition_v102('observe',p_request,p_run,p_attempt,p_head,p_observed,NULL,NULL);
 ELSIF v.run_id IS DISTINCT FROM p_run OR v.attempt IS DISTINCT FROM p_attempt OR v.head_sha IS DISTINCT FROM p_head THEN RETURN false;
 END IF;
 INSERT INTO public.perf_publisher_history_v103(run_id,attempt,head_sha) VALUES(p_run,p_attempt,p_head);
 UPDATE public.perf_publisher_claim_v103 SET owner_run=p_run,owner_attempt=p_attempt,owner_head=p_head WHERE singleton;
 RETURN true;
END $controller$;
REVOKE ALL ON FUNCTION public.perf_claim_controller_v110(uuid,bigint,integer,text,timestamptz,timestamptz) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.perf_claim_controller_v110(uuid,bigint,integer,text,timestamptz,timestamptz) TO service_role;
-- Old controller claim cannot bypass the authenticated-run timestamp contract.
REVOKE EXECUTE ON FUNCTION public.perf_claim_controller_v103(uuid,bigint,integer,text) FROM PUBLIC,anon,authenticated,service_role;
DO $acl$
BEGIN
 IF has_function_privilege('anon','public.perf_claim_controller_v110(uuid,bigint,integer,text,timestamptz,timestamptz)','EXECUTE')
 OR has_function_privilege('authenticated','public.perf_claim_controller_v110(uuid,bigint,integer,text,timestamptz,timestamptz)','EXECUTE')
 OR has_function_privilege('service_role','public.perf_claim_controller_v103(uuid,bigint,integer,text)','EXECUTE') THEN RAISE EXCEPTION 'PERF admission ACL drift'; END IF;
END $acl$;
COMMIT;

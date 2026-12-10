import sys
import unittest
import os
from datetime import date,datetime,timezone
from types import SimpleNamespace
from unittest.mock import patch,Mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import agent_shadow_v18 as shadow
from agent_shadow_v18 import weights,dietz_week,valid_selection
class ShadowTests(unittest.TestCase):
    def test_weights(self):
        a={"status":"RECORDED_AUTOMATED_RECONCILED","nav":100,"cash":1,"holdings":[{"id":"QQQ","currency":"USD","value":66.667},{"id":"0050","currency":"TWD","value":32.333}]}
        rows=weights(a)
        self.assertEqual(sum(r["baseline_bps"] for r in rows),10000)
        self.assertTrue(all(r["baseline_bps"]==r["alternative_bps"] for r in rows))
        with self.assertRaises(ValueError):weights({**a,"cash":-1})
    def test_dietz(self):
        self.assertAlmostEqual(dietz_week(100,115,[(0,10)]),5/110)
        self.assertEqual(dietz_week(100,110,[]),0.1)
    def test_selection(self):
        rows=[["SH_WEEK_RET","RETURN","ret",1,"%"],["SH_MAX_WEIGHT","REBALANCE","weight",20,"%"]]
        x={"contract":"CRO_EVIDENCE_SELECTION_V120","focus_ids":["SH_WEEK_RET","SH_MAX_WEIGHT"],"decision_draft":"REVIEW_ONLY","scenario_draft":"NONE"}
        self.assertTrue(valid_selection(x,rows))
        self.assertFalse(valid_selection({**x,"decision_draft":"EXECUTION_REPORTED"},rows))
        self.assertFalse(valid_selection({**x,"focus_ids":["SH_WEEK_RET","SH_WEEK_RET"]},rows))
class ReadinessTests(unittest.TestCase):
    def test_taipei_window(self):
        sat=date(2026,12,12)
        for iso,latest,expected in [
            ("2026-12-09T15:36:00+00:00",date(2026,12,5),"SKIPPED_OUTSIDE_WINDOW"),
            ("2026-12-11T16:00:00+00:00",date(2026,12,5),"WAITING_FOR_NAV"),
            ("2026-12-12T01:00:00+00:00",sat,"ELIGIBLE"),
            ("2026-12-13T15:59:59+00:00",sat,"ELIGIBLE"),
            ("2026-12-13T16:00:00+00:00",sat,"SKIPPED_OUTSIDE_WINDOW")]:
            with self.subTest(iso=iso):
                self.assertEqual(shadow.nav_gate(latest,datetime.fromisoformat(iso)),expected)
        with self.assertRaisesRegex(ValueError,"FUTURE_NAV"):
            shadow.nav_gate(sat,datetime(2026,12,9,tzinfo=timezone.utc))

    def test_live_skip_before_write(self):
        client=Mock()
        with patch.dict(sys.modules,{"requests":Mock()}),patch.object(shadow,"build_context",side_effect=shadow.ShadowSkip("SKIPPED_OUTSIDE_WINDOW")),patch("builtins.print") as log:
            shadow.generate(client,{},"owner","model",28,0,datetime(2026,12,9,tzinfo=timezone.utc))
            log.assert_called_once_with("SHADOW_SKIPPED_OUTSIDE_WINDOW")
        self.assertEqual(client.mock_calls,[])

    def test_manual_dry_run_never_calls_live_paths(self):
        client=Mock()
        q=SimpleNamespace(SUPABASE_TABLE="portfolio_db",PORTFOLIO_ROW_ID=1,connect_supabase=lambda:client)
        env={"AGENT_SHADOW_ENABLED":"true","AGENT_SHADOW_DRY_RUN":"true","SUPABASE_SERVICE_ROLE_KEY":"test-only"}
        with patch.dict(os.environ,env),patch.dict(sys.modules,{"update_stock_meta":q}),patch.object(shadow,"config",return_value=("owner","model",28,0)),patch.object(shadow,"read_portfolio",return_value={}),patch.object(shadow,"build_context",return_value={"nav_date":"2026-12-05"}) as build,patch.object(shadow,"nav_gate",return_value="SKIPPED_OUTSIDE_WINDOW"),patch.object(shadow,"outcomes") as outcomes,patch.object(shadow,"generate") as generate,patch("builtins.print") as log:
            shadow.main()
            self.assertTrue(build.call_args.kwargs["dry_run"])
            outcomes.assert_not_called()
            generate.assert_not_called()
            log.assert_called_once_with("SHADOW_DRY_RUN_PASS SKIPPED_OUTSIDE_WINDOW RESEARCH_ONLY NO_MODEL_CALL NO_WRITE")
        self.assertEqual(client.mock_calls,[])

    def test_safe_failure_codes(self):
        self.assertEqual(shadow.failure_code(ValueError("ANCHOR_UNVERIFIED")),"SHADOW_BLOCKED_ANCHOR_UNVERIFIED")
        self.assertEqual(shadow.failure_code(RuntimeError("NO_RETRY")),"SHADOW_FAILED_NO_RETRY")
        self.assertEqual(shadow.failure_code(ValueError("private payload")),"SHADOW_FAILED_UNCLASSIFIED")
        self.assertEqual(shadow.failure_code(shadow.ShadowSkip("WAITING_FOR_NAV")),"SHADOW_FAILED_POST_START_ELIGIBILITY")

class TelemetryTests(unittest.TestCase):
    def test_safe_classification(self):
        from agent_research_telemetry_v1861 import classify
        self.assertEqual(classify("SHADOW",0,"SHADOW_DRY_RUN_PASS ELIGIBLE"),("PASS","SHADOW_DRY_RUN_PASS"))
        self.assertEqual(classify("SHADOW",0,"SHADOW_WAITING_FOR_NAV"),("WAITING","SHADOW_WAITING_FOR_NAV"))
        self.assertEqual(classify("TRADE",0,"TRADE_DETECTION_UNCHANGED"),("UNCHANGED","TRADE_DETECTION_UNCHANGED"))
        self.assertEqual(classify("SHADOW",1,"SHADOW_BLOCKED_ANCHOR_UNVERIFIED: private payload"),("BLOCKED","SHADOW_BLOCKED_ANCHOR_UNVERIFIED"))
        self.assertEqual(classify("SHADOW",1,"SHADOW_DRY_RUN_PASS"),("FAILED","WORKER_RESULT_UNCONFIRMED"))
        self.assertEqual(classify("TRADE",0,"SHADOW_DRY_RUN_PASS"),("FAILED","WORKER_RESULT_UNCONFIRMED"))
    def test_health_allowlist(self):
        from agent_research_telemetry_v1861 import health_payload
        r=health_payload({"nav_date":"2026-12-05","verified_contiguous_weeks":3,"coverage":{"XRAY":"RECEIPTED_HOLDINGS_EX_CASH","EVT":"private payload","secret":"private value"},"assets":["secret"]},"SKIPPED_OUTSIDE_WINDOW")
        self.assertEqual(r,{"nav_date":"2026-12-05","verified_weeks":3,"gate":"SKIPPED_OUTSIDE_WINDOW","coverage":{"XRAY":"RECEIPTED_HOLDINGS_EX_CASH","EVT":"UNRECOGNIZED_STATUS"}})
    def test_diagnostics_health_allowlist(self):
        from agent_research_telemetry_v1861 import health_payload
        r=health_payload({"nav_date":"2026-12-05","verified_contiguous_weeks":1,"coverage":{"XRAY":"UNAVAILABLE_UNBOUND_SOURCE"},"source_diagnostics":{"XRAY":["MARKET_AFTER_NAV","private payload"],"secret":["RECEIPT_MISSING"]},"nav_break":{"date":"2026-11-21","reason":"ANCHOR_NOT_AUTOMATED"},"source_mode":"SAVED_RECEIPTS","eligible_evidence_count":3},"SKIPPED_OUTSIDE_WINDOW")
        self.assertEqual(r["source_diagnostics"],{"XRAY":["MARKET_AFTER_NAV"]})
        self.assertEqual(r["nav_break"]["date"],"2026-11-21")
        self.assertEqual(r["eligible_evidence_count"],3)
if __name__=="__main__":unittest.main()

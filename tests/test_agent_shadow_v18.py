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
class NavSampleAuditTests(unittest.TestCase):
    def test_audit_counts_and_worker_parity(self):
        from datetime import timedelta
        from agent_evidence_nav_audit_v193 import build_audit, canonical, matches_governance, OK
        end=date(2026,12,12)
        days=[end-timedelta(weeks=i) for i in range(53)]
        codes={days[i]:OK for i in (0,1,2,4,5)}
        codes[days[3]]="ANCHOR_NOT_AUTOMATED"
        codes[days[6]]="ANCHOR_NEGATIVE_CASH"
        codes[days[7]]="ANCHOR_LEDGER_OR_MARK_RECONCILIATION_FAILED"
        row={"history_data":[{"date":str(d),"private":"do not store"} for d in codes]+[{"date":str(days[8])}]*2}
        def read(row,d):
            c=codes[d]
            return {"status":OK if c==OK else "UNAVAILABLE","reason":c,"nav":100}
        known={d:read(row,d) for d in days[:4]}
        dates=list(reversed(days[:3]))
        worker={"weekly":{"eligible":2,"expected":2,"end_dates":[str(days[1]),str(end)],"psr_n":None},
                "provenance":{"first_nav":str(days[2]),"last_nav":str(end),"alpha_cache":"UNAVAILABLE"},
                "coverage":{"COMMON_WEEKLY_ALPHA":"UNAVAILABLE"}}
        audit=build_audit(row,end,dates,worker,read,known)
        self.assertEqual(audit["verified_weeks"],2)
        self.assertEqual(audit["first_break"],[str(days[3]),"ANCHOR_NOT_AUTOMATED"])
        self.assertEqual(audit["certified_anchors"],5)
        self.assertEqual(audit["unused_certified_endpoint_pairs"],1)
        self.assertEqual(audit["recorded_uncertified_anchors"],3)
        self.assertEqual(audit["duplicate_anchors"],1)
        self.assertEqual(audit["missing_anchors"],44)
        self.assertEqual((audit["remaining_26"],audit["remaining_52"]),(24,50))
        self.assertNotIn("private",str(audit))
        self.assertEqual(canonical(audit,str(end),2),audit)
        self.assertIsNone(canonical(audit,str(end),3))
        self.assertIsNone(canonical({**audit,"risk_weeks":3},str(end),2))
        self.assertTrue(matches_governance(audit,{"statistical_governance":{"rows":[{"id":"EFF_SHARPE","sample_count":2},{"id":"RISK_APPROVED_TE","sample_count":40}]}}))
        self.assertFalse(matches_governance(audit,{"statistical_governance":{"rows":[{"id":"EFF_SHARPE","sample_count":52}]}}))
        self.assertFalse(matches_governance(audit,{"statistical_governance":{"rows":[{"id":"SPY_ADJ_ALPHA","sample_count":2}]}}))
        with self.assertRaisesRegex(ValueError,"NAV_PANEL_WORKER_MISMATCH"):
            build_audit(row,end,dates,{**worker,"weekly":{**worker["weekly"],"end_dates":[str(end)]}},read,known)
        from agent_research_telemetry_v1861 import split_health, health_payload
        # Use an independently valid compact review and governance receipt.
        from agent_research_telemetry_v1861 import COVERAGE_KEYS
        preview={k:{"registered":0,"candidates":0,"blocked":0,"unavailable":0,"status":"ADAPTER_PENDING"} for k in
            ("PORT","HOLD","MON","LEDG","PERF","ATTR","RISK","RCTL","MKT","ECON","OPT","AGENT","ALOC","AUDT")}
        review={"version":"CRO_REVIEW_V191","legacy_count":0,"matched_count":0,"mismatch_count":0,"review_count":0,"focus_count":0,"overlap":0,"legacy_focus":[],"review_focus":[]}
        governance={"version":"CRO_STATISTICAL_GOVERNANCE_V192","rows":[],"legacy_focus_eligible":[],"prior_review_focus":[],"governed_review_focus":[]}
        sel={"contract":"CRO_REVIEW_SELECTION_V191","provider_permission":False,"execution_permission":False,"eligible_count":0,"legacy_details":[],"review_details":[],"statistical_governance":governance}
        ctx={"nav_date":str(end),"verified_contiguous_weeks":2,"nav_break":{"date":str(days[3]),"reason":"ANCHOR_NOT_AUTOMATED"},"cross_module_preview":preview,"cro_review_preview":review,"cro_selection_preview":sel,"nav_sample_audit":audit}
        health=health_payload(ctx,"ELIGIBLE")
        self.assertEqual(health["nav_sample_audit"],audit)
        summary,detail=split_health(health)
        self.assertNotIn("nav_sample_audit",summary)
        self.assertEqual(detail["health"]["nav_sample_audit"],audit)
        self.assertEqual(health_payload({**health,"verified_contiguous_weeks":2},"ELIGIBLE"),health)
        bad={**audit,"certified_anchors":99}
        rejected=health_payload({**ctx,"nav_sample_audit":bad},"ELIGIBLE")
        self.assertEqual(rejected["nav_sample_audit_error"],"AUDIT_BLOCKED")
        self.assertNotIn("nav_sample_audit",rejected)
        self.assertEqual(rejected["cro_selection_preview"],sel)
    def test_complete_window_and_duplicate_break(self):
        from datetime import timedelta
        from agent_evidence_nav_audit_v193 import canonical, VERSION, OK
        end=date(2026,12,12)
        rows=[[str(end-timedelta(weeks=i)),OK] for i in range(53)]
        raw={"version":VERSION,"nav_date":str(end),"anchors":rows,"risk_weeks":52,"psr_weeks":52,"alpha_weeks":52}
        audit=canonical(raw,str(end),52)
        self.assertIsNone(audit["first_break"])
        self.assertEqual(audit["remaining_52"],0)
        rows[2][1]="NAV_DUPLICATE"
        raw.update(risk_weeks=1,psr_weeks=None,alpha_weeks=None)
        self.assertEqual(canonical(raw,str(end),1)["first_break"],rows[2])

class NavResearchLaneTests(unittest.TestCase):
    def test_separate_lanes_cash_flows_and_matched_weeks(self):
        from datetime import timedelta
        from agent_evidence_nav_lanes_v194 import build, canonical, metrics, dietz, matches_actual_governance, RECON_BASIS
        from agent_evidence_nav_audit_v193 import OK, VERSION as AUDIT_VERSION, canonical as audit_canonical
        end=date(2026,1,10); first=end-timedelta(weeks=6)
        days=[end-timedelta(weeks=i) for i in range(53)]
        recorded={str(d):1000+2*(d-first).days for d in [days[i] for i in (0,1,2,3,5,6)]}
        nav={datetime.fromisoformat(k):v for k,v in recorded.items()}
        tx_day=end-timedelta(days=3)
        tx=[{"date":datetime.combine(tx_day,datetime.min.time()),"type":"deposit","flow":20}]
        codes=[OK if i<3 else "ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED" if i in (3,5,6) else "NAV_MISSING" for i in range(53)]
        audit=audit_canonical({"version":AUDIT_VERSION,"nav_date":str(end),"anchors":[[str(d),c] for d,c in zip(days,codes)],"risk_weeks":2,"psr_weeks":None,"alpha_weeks":None},str(end),2)
        rf=1.5
        # Most recent return weights a deposit 3/7; previous week has no flows.
        a,b,c=[recorded[str(d)] for d in days[:3]]
        returns=[(a-b-20)/(b+20*3/7),(b-c)/c]
        self.assertAlmostEqual(dietz(b,a,[(4,20)]),returns[0])
        m=metrics(returns,rf)
        worker={"weekly":{"eligible":2,"vol":m["annualized_vol_pct"],"sharpe":m["sharpe"]},
                "return_diagnostics":{"annualized_dietz_pct":m["annualized_dietz_pct"]}}
        parent={"nav_as_of":str(end),"financial_econometrics":{"version":"fixture","detail_sha256":"a"*64}}
        row={"performance_attribution":parent}
        now=datetime(2026,1,11,tzinfo=timezone.utc)
        args=(row,nav,tx,list(reversed(days[:3])),worker,{"rfPct":rf},audit)
        unavailable=build(*args,None,now)
        self.assertEqual([x["weeks"] for x in unavailable["lanes"]],[2,3,0])
        self.assertEqual([x["valid_intervals"] for x in unavailable["lanes"]],[2,4,0])
        self.assertEqual(unavailable["comparisons"][0]["matched_weeks"],2)
        self.assertEqual(unavailable["comparisons"][0]["max_abs_diff_pp"],0)
        self.assertIsNone(unavailable["lanes"][2]["sharpe"])
        self.assertFalse(unavailable["ranking_permission"])
        self.assertEqual(canonical(unavailable,str(end),audit),unavailable)
        self.assertTrue(matches_actual_governance(unavailable,{"statistical_governance":{"rows":[{"id":"EFF_SHARPE","value":m["sharpe"]}]}}))
        self.assertFalse(matches_actual_governance(unavailable,{"statistical_governance":{"rows":[{"id":"EFF_SHARPE","value":99}]}}))
        daily=[]
        for i in range(43):
            d=first+timedelta(days=i); cash=20 if d>=tx_day else 0; v=1000+1.8*i
            daily.append({"date":str(d),"recorded_nav_twd":recorded.get(str(d)),"reconstructed_nav_twd":v,
                          "marked_assets_twd":v-cash,"implied_cash_twd":cash,"ledger_cashflow_cumulative_twd":cash,
                          "external_flow_twd":20 if d==tx_day else 0,"reason":None,"missing":[]})
        detail={"version":"fixture","status":"RESEARCH_ONLY","research_only":True,"execution_permission":False,
                "panel":{"nav_as_of":str(end),"observed_at":"2026-01-10T13:00:00Z"},
                "daily_nav_reconstruction":{"version":"1.0.11","basis":RECON_BASIS,"research_only":True,
                    "execution_permission":False,"historical_pit_training_rows":0,"opening_cash_independently_verified":False,
                    "opening_cash_offset_twd":0,"anchor_date":str(first),"rows":daily}}
        result=build(*args,detail,now)
        self.assertEqual(result["reconstruction_source"],"VERIFIED_ECON_DETAIL")
        self.assertEqual([x["weeks"] for x in result["lanes"]],[2,3,6])
        self.assertEqual(result["comparisons"][2]["matched_weeks"],4)
        self.assertGreater(result["nav_residuals"]["max_abs_nav_diff_pct"],0)
        self.assertEqual(canonical(result,str(end),audit),result)
        self.assertIsNone(canonical({**result,"ranking_permission":True,"rows":[]},str(end),audit))
        daily[-3]["ledger_cashflow_cumulative_twd"]=999
        broken=build(*args,detail,now)
        self.assertIsNone(broken["rows"][0][3])
        self.assertEqual(broken["rows"][0][4],"IDENTITY_OR_FLOW_MISMATCH")
        self.assertEqual(broken["lanes"][1],result["lanes"][1])
        self.assertEqual(broken["lanes"][2]["weeks"],0)
        self.assertGreater(broken["lanes"][2]["valid_intervals"],0)

class CashReconciliationTests(unittest.TestCase):
    def test_replay_and_constant_offset_sensitivity(self):
        from datetime import timedelta
        from copy import deepcopy
        from agent_evidence_cash_reconciliation_v195 import build, canonical
        from econometrics_history_audits import cash_audit
        from econometrics_nav_followups import precision_audit, cutoff_reconciliation
        end=date(2026,1,10);first=end-timedelta(days=21)
        def event(i,t,amount):
            return {"date":datetime.combine(first+timedelta(days=i),datetime.min.time()),"type":t,
                    "ticker":"","category":"","qty":0,"flow":amount}
        tx=[event(0,"deposit",100),event(8,"expense",-3050),event(8,"expense",-3050),event(15,"deposit",7000)]
        ev=[{"date":str(x["date"].date()),"type":x["type"],"ticker":"","category":"","amount_twd":x["flow"],
             "instrument_currency_status":"NOT_APPLICABLE","settlement_evidence":"UNAVAILABLE","transaction_fx_evidence":"UNAVAILABLE"} for x in tx]
        rows=[];cash=0
        for i in range(22):
            d=first+timedelta(days=i)
            cash+=sum(x["flow"] for x in tx if x["date"].date()==d)
            nav=10000+cash
            external=sum(x["flow"] for x in tx if x["date"].date()==d and x["type"] in ("deposit","withdraw"))
            rows.append({"date":str(d),"recorded_nav_twd":nav if i%7==0 else None,"marked_assets_twd":10000,
                "ledger_cashflow_cumulative_twd":cash,"implied_cash_twd":cash,"external_flow_twd":external,
                "reconstructed_nav_twd":nav if cash>=0 else None,"missing":[],"reason":"NEGATIVE_IMPLIED_CASH" if cash<0 else None})
        daily={"anchor_date":str(first),"opening_cash_offset_twd":0,"rows":rows}
        audit=cash_audit(daily,{"events":ev,"captures":[]})
        detail={"daily_nav_reconstruction":daily,"historical_cash_audit":audit,
                "ledger_precision_audit":precision_audit(audit),"valuation_cutoff_audit":cutoff_reconciliation(daily,audit)}
        row={"performance_attribution":{"nav_as_of":str(end),"financial_econometrics":{"detail_sha256":"a"*64}}}
        lanes={"reconstruction_source":"VERIFIED_ECON_DETAIL","nav_date":str(end),"detail_sha256":"a"*64,"rf_pct":1.5,
            "rows":[[str(end-timedelta(weeks=i)),None,0 if i<3 else None,0 if i==2 else None,"OK" if i==2 else "DAILY_GAP",0 if i==0 else None] for i in range(52)]}
        original=deepcopy((row,tx,detail,lanes))
        result=build(row,tx,detail,lanes)
        self.assertEqual((row,tx,detail,lanes),original)
        self.assertEqual(result["negative_days"],7)
        self.assertEqual(result["minimum_cash_twd"],-6000)
        self.assertEqual(result["episodes"],[[str(first+timedelta(days=8)),str(first+timedelta(days=14)),7]])
        self.assertEqual(result["triggers"][0]["net_flow_twd"],-6100)
        self.assertEqual(result["diagnostics"]["duplicate_candidate_groups"],1)
        self.assertEqual(result["diagnostics"]["duplicate_candidate_excess"],1)
        self.assertEqual([x["negative_days"] for x in result["scenarios"]],[7,7,0,0])
        self.assertEqual([x["valid_weeks"] for x in result["scenarios"]],[1,1,3,3])
        self.assertEqual([x["weeks"] for x in result["scenarios"]],[0,0,3,3])
        self.assertEqual(result["scenarios"][3]["shift_twd"],6000)
        self.assertEqual(result["latest_recorded_nav_twd"],11000)
        self.assertEqual(result["scenarios"][0]["latest_nav_twd"],11000)
        self.assertEqual(result["scenarios"][3]["latest_nav_diff_twd"],6000)
        self.assertFalse(result["ledger_write_permission"])
        self.assertEqual(canonical(result,lanes),result)
        bad=deepcopy(result);bad["scenarios"][0]["returns"][0]=.01
        self.assertIsNone(canonical(bad,lanes))
        changed=deepcopy(detail);changed["historical_cash_audit"]["evidence"]["events"][0]["amount_twd"]=101
        with self.assertRaisesRegex(ValueError,"ECON_CASH_REPLAY_MISMATCH"):
            build(row,tx,changed,lanes)
        with self.assertRaisesRegex(ValueError,"SOURCE_UNAVAILABLE"):
            build(row,tx,detail,{**lanes,"reconstruction_source":"UNAVAILABLE"})
    def test_detail_budget_preserves_prior_research(self):
        from agent_research_telemetry_v1861 import split_health
        health={"nav_date":"2026-01-10","cro_selection_preview":{"contract":"fixture"},
                "nav_sample_audit":{"fixture":True},"nav_research_lanes":{"fixture":True},
                "cash_reconciliation":{"fixture":"x"*17000}}
        summary,detail=split_health(health)
        self.assertEqual(summary["cash_reconciliation_error"],"CASH_RESEARCH_BLOCKED")
        self.assertNotIn("cash_reconciliation",detail["health"])
        self.assertIn("nav_research_lanes",detail["health"])
        self.assertEqual(summary["cash_reconciliation_reason"],"DETAIL_BUDGET_EXCEEDED")
        health["cash_reconciliation"]={"version":"CRO_CASH_RECONCILIATION_V195",
            "research_only":True,"execution_permission":False,"ranking_permission":False,
            "ledger_write_permission":False,"fixture":"x"*17000}
        summary,detail=split_health(health)
        self.assertIn("cash_reconciliation",detail["health"])
        self.assertNotIn("cash_reconciliation",summary)
        health["cash_reconciliation"]["fixture"]="x"*33000
        summary,detail=split_health(health)
        self.assertEqual(summary["cash_reconciliation_reason"],"DETAIL_BUDGET_EXCEEDED")
        self.assertNotIn("cash_reconciliation",detail["health"])
        self.assertIn("nav_research_lanes",detail["health"])

class NavRemediationTests(unittest.TestCase):
    def test_real_capture_proof_hybrid_preview_and_no_write(self):
        from datetime import timedelta
        from copy import deepcopy
        import pandas as pd
        from agent_evidence_nav_remediation_v196 import build,canonical,windows
        from agent_evidence_cash_reconciliation_v195 import build as cash_build
        from agent_evidence_nav_lanes_v194 import rounded
        from econometrics_history_audits import cash_audit
        from econometrics_nav_followups import precision_audit,cutoff_reconciliation
        from econometrics_extended_cov_cash import cash_root_audit,capture_mark_evidence
        from performance_pit_nav import ledger_fingerprint,validate_snapshot
        from nav_crypto_recovery_v2410 import utc_day,POLICY
        end=date(2026,1,10);first=end-timedelta(days=21);gap=end-timedelta(days=1)
        def event(i,t,amount,ticker="",qty=0,category=""):
            return {"date":pd.Timestamp(first+timedelta(days=i)),"type":t,"ticker":ticker,"category":category,"qty":qty,"flow":amount}
        tx=[event(0,"deposit",1000),event(0,"buy",-900,"BTC-USD",1,"加密貨幣"),event(8,"expense",-60)]
        ev=[{"date":str(x["date"].date()),"type":x["type"],"ticker":x["ticker"],"category":x["category"],"amount_twd":x["flow"],
             "instrument_currency_status":"MATCH" if x["type"]=="buy" else "NOT_APPLICABLE","settlement_evidence":"UNAVAILABLE","transaction_fx_evidence":"UNAVAILABLE"} for x in tx]
        price=940/30;start=utc_day(pd.Timestamp(gap))
        proof={"version":"2.4.13","policy":POLICY,"source":"Coinbase Exchange spot USD","cross_check_source":"Kraken spot USD",
            "instrument_id":"BTC-USD","currency":"USD","basis":"completed_utc_spot_close","expected_session":str(gap),
            "bucket_start_utc":start,"bucket_end_utc":start+86400,"venue_limit":.005,"reference_limit":.01,
            "overlap_count":6,"venue_max_gap":0.001,"reference_max_gap":0.002,"target_gap":0,
            "coinbase_close":price,"kraken_close":price}
        h={"ticker":"BTC-USD","shares":1,"native_price":price,"fx_to_twd":30,"market_value_twd":940,
           "category":"加密貨幣","currency":"USD","quote_kind":"crypto_daily_close","calendar":None,
           "price_source":"verified_daily_mark","price_provider":"Coinbase Exchange spot USD","instrument_id":"BTC-USD",
           "quote_as_of":str(gap),"quote_recovery":proof}
        record={"date":str(end),"assets":980,"valuation":{"version":"v2","date":str(end),"captured_at":"2026-01-10T02:30:00Z",
            "capture_mode":"automated_completed_daily_marks","cutoff_date":str(gap),"ledger_count":len(tx),"ledger_fingerprint":ledger_fingerprint(tx),
            "quote_dates_verified":True,"quote_timestamps_verified":False,"fx_quote_date":str(gap),"fx_price_source":"fixture",
            "fx_usdtwd":30,"cash_twd":40,"nav_cash_twd":40,"holdings":[h],"invested_twd":940,"nav_unrounded_twd":980}}
        cap=validate_snapshot(record,tx)
        rows=[]
        for i in range(22):
            d=first+timedelta(days=i);raw=100 if i<8 else 40;c=raw-50;mv=900+2*i
            recorded=mv+c if i%7==0 else None
            if d==end:recorded=980
            rows.append({"date":str(d),"recorded_nav_twd":recorded,"marked_assets_twd":None if d==gap else mv,
                "ledger_cashflow_cumulative_twd":raw,"implied_cash_twd":c,"external_flow_twd":1000 if i==0 else 0,
                "reconstructed_nav_twd":mv+c if c>=0 and d!=gap else None,
                "missing":[{"ticker":"BTC-USD","reason":"MISSING_PRICE"}] if d==gap else [],
                "reason":"INCOMPLETE_MARKS" if d==gap else "NEGATIVE_IMPLIED_CASH" if c<0 else None})
        daily={"anchor_date":str(first),"opening_cash_offset_twd":-50,"rows":rows}
        econ_cash=cash_audit(daily,{"events":ev,"captures":[]})
        root=cash_root_audit(econ_cash,capture_mark_evidence({str(end):cap}))
        detail={"daily_nav_reconstruction":daily,"historical_cash_audit":econ_cash,"cash_root_cause_audit":root,
                "ledger_precision_audit":precision_audit(econ_cash),"valuation_cutoff_audit":cutoff_reconciliation(daily,econ_cash)}
        row={"history_data":[record],"performance_attribution":{"nav_as_of":str(end),"financial_econometrics":{"detail_sha256":"a"*64}}}
        lanes={"reconstruction_source":"VERIFIED_ECON_DETAIL","nav_date":str(end),"detail_sha256":"a"*64,"rf_pct":1.5,
            "rows":[[str(end-timedelta(weeks=i)),None,0 if i<3 else None,rounded(14/950) if i==2 else None,"OK" if i==2 else "DAILY_GAP",None] for i in range(52)]}
        cash=cash_build(row,tx,detail,lanes)
        original=deepcopy((row,tx,detail,lanes,cash))
        result=build(row,tx,detail,lanes,cash)
        self.assertEqual((row,tx,detail,lanes,cash),original)
        self.assertEqual(result["gap_count"],1)
        self.assertEqual(result["patches"][0]["symbols"],["BTC-USD"])
        self.assertEqual(result["cash_root"]["offset_only_negative_days"],14)
        self.assertEqual([s["before"]["latest"]["weeks"] for s in result["scenarios"]],[0,0,0,0])
        self.assertEqual([s["after"]["latest"]["weeks"] for s in result["scenarios"]],[0,3,3,3])
        self.assertEqual(result["scenarios"][3]["before"]["longest"]["weeks"],2)
        self.assertEqual(result["scenarios"][3]["restored_weeks"],[str(end)])
        self.assertEqual(result["scenarios"][3]["comparison"]["baseline_mean_diff_pp"],0)
        self.assertEqual(result["preview_returns"][3][0],rounded(14/928))
        self.assertEqual(canonical(result,lanes,cash),result)
        bad=deepcopy(result);bad["preview_returns"][3][0]=.99
        self.assertIsNone(canonical(bad,lanes,cash))
        changed=deepcopy(row);changed["history_data"][0]["valuation"]["holdings"][0]["quote_recovery"]["target_gap"]=.1
        denied=build(changed,tx,detail,lanes,cash)
        self.assertEqual(denied["patches"],[])
        self.assertEqual(denied["preview_returns"],[s["returns"] for s in cash["scenarios"]])
        self.assertFalse(result["pit_permission"])
        self.assertFalse(result["ledger_write_permission"])
    def test_longest_tie_and_budget_isolation(self):
        from agent_evidence_nav_remediation_v196 import windows
        from agent_research_telemetry_v1861 import split_health
        w=windows([None,.01,.02,None,.03,.04],date(2026,1,10),1.5)
        self.assertEqual(w["latest"]["weeks"],0)
        self.assertEqual(w["longest"]["weeks"],2)
        self.assertEqual(w["longest"]["end"],"2026-01-03")
        health={"nav_date":"2026-01-10","cro_selection_preview":{"contract":"fixture"},
            "cash_reconciliation":{"version":"CRO_CASH_RECONCILIATION_V195","research_only":True,"execution_permission":False,
                "ranking_permission":False,"ledger_write_permission":False,"fixture":"x"*17000},
            "nav_remediation":{"fixture":"x"*17000}}
        summary,detail=split_health(health)
        self.assertEqual(summary["nav_remediation_error"],"REMEDIATION_BLOCKED")
        self.assertNotIn("nav_remediation",detail["health"])
        self.assertIn("cash_reconciliation",detail["health"])

class StatisticalUncertaintyTests(unittest.TestCase):
    def test_module_determinism_hac_and_gates(self):
        from datetime import timedelta
        from agent_research_telemetry_v1861 import build_uncertainty_module,health_bytes
        from statsmodels.regression.linear_model import OLS
        import numpy as np
        end=date(2026,12,12)
        identity={"run_id":"123","run_attempt":1}
        returns=[.004+.012*np.sin(i*.7)+.007*np.cos(i*.23) for i in range(35)]
        rows=[[str(end-timedelta(weeks=i)),float(returns[i]) if i<2 else None,float(returns[i]) if i<31 else None,None,"DAILY_GAP",None] for i in range(52)]
        raw=[float(x) for x in returns]+[None]*17
        detail={"nav_date":str(end),"health":{"nav_research_lanes":{"nav_date":str(end),"rows":rows,"rf_pct":1.5,"detail_sha256":"a"*64},
            "nav_remediation":{"nav_date":str(end),"detail_sha256":"a"*64,"ranking_permission":False,"pit_permission":False,
                "preview_returns":[[None]*52,raw[:31]+[None]*21,raw,raw]}}}
        v=build_uncertainty_module(detail,identity)
        self.assertIsNotNone(v)
        self.assertEqual(v,build_uncertainty_module(detail,identity))
        self.assertLess(health_bytes(v),15000)
        self.assertEqual([x["weeks"] for x in v["rows"]],[2,31,0,0,31,35,35])
        self.assertEqual(v["rows"][0]["bootstrap"],[])
        self.assertIsNone(v["rows"][0]["psr"])
        self.assertEqual(v["holm_family_size"],7)
        self.assertEqual(v["holm_available_tests"],4)
        self.assertEqual(v["dsr_status"],"BLOCKED_NO_TRIAL_REGISTRY")
        self.assertFalse(v["ranking_permission"])
        for i in [1,4,5,6]:
            r=v["rows"][i]
            self.assertEqual([b["block_weeks"] for b in r["bootstrap"]],[2,4,8])
            self.assertTrue(all(z["valid_draws"]==1000 and z["ci95"][0]<=z["ci95"][1] for b in r["bootstrap"] for z in b["intervals"]))
            self.assertFalse(r["formal_inference_permission"])
            self.assertLessEqual(r["hac"][1]["effective_n_capped"],r["weeks"])
        xs=np.asarray(returns[:31][::-1])-np.expm1(np.log1p(.015)/52)
        fit=OLS(xs,np.ones((len(xs),1))).fit(cov_type="HAC",cov_kwds={"maxlags":4,"use_correction":False})
        self.assertAlmostEqual(v["rows"][1]["hac"][1]["mean_se_weekly_pct"],float(fit.bse[0])*100,places=8)
        self.assertEqual(v["paired"][-1]["weeks"],31)
        self.assertEqual(v["paired"][-1]["paired_block4_ci95_pp"],[0,0])
        self.assertIsNone(build_uncertainty_module(None,identity))
        detail["health"]["nav_research_lanes"]["rows"][1][0]="2026-01-01"
        self.assertIsNone(build_uncertainty_module(detail,identity))

class DecisionQualityTests(unittest.TestCase):
    def test_native_scorecards_and_exact_input(self):
        from agent_evidence_decision_quality_v198 import build,valid_rows
        rows=[["EFF_SHARPE","EFFICIENCY","Sharpe",-33.7,""],["RET_DIETZ","RETURN","Dietz",-75.77,"%"]]
        p={"nav_date":"2026-12-12","rows":rows,"rule_focus_ids":["EFF_SHARPE","RET_DIETZ"],"source_manifest_sha256":"a"*64}
        detail={"nav_date":p["nav_date"],"health":{"cro_review_preview":{"legacy_focus":p["rule_focus_ids"],"review_focus":["ALOC_BAND_BREACH_COUNT"]}},
            "selection":{"legacy_details":[{"id":r[0],"value":r[3],"unit":r[4]} for r in rows],
            "review_details":[{"id":"ALOC_BAND_BREACH_COUNT"}],"statistical_governance":{"version":"CRO_STATISTICAL_GOVERNANCE_V192","rows":[]}}}
        identity={"run_id":"10","run_attempt":1}
        v=build(detail,identity,p,{"status":"NO_SAVED_RUN"},"b"*40)
        self.assertFalse(v["scores"][0]["statistical_gate_pass"])
        self.assertTrue(v["scores"][1]["statistical_gate_pass"])
        self.assertEqual(v["pairs"][0]["basis"],"DIFFERENT_NATIVE_UNIVERSES")
        sel={"contract":"CRO_EVIDENCE_SELECTION_V120","focus_ids":["RET_DIETZ","EFF_SHARPE"],"decision_draft":"DEFER","scenario_draft":"NONE"}
        gem={"status":"MATCHED_LEGACY_INPUT","selection":sel,"run_id":"fixture"}
        v=build(detail,identity,p,gem,"b"*40)
        self.assertEqual(v["pairs"][0]["overlap"],2)
        self.assertEqual(v["pairs"][0]["basis"],"EXACT_LEGACY_INPUT")
        self.assertFalse(v["execution_permission"])
        self.assertEqual(v["numeric_claims"],"NOT_APPLICABLE_STRUCTURED_IDS")
        self.assertIsNone(build(detail,identity,p,{**gem,"selection":{**sel,"numeric_claim":99}},"b"*40))
        self.assertIsNone(build(detail,identity,p,{**gem,"selection":{**sel,"focus_ids":["RET_DIETZ","MADE_UP"]}},"b"*40))
        self.assertFalse(valid_rows(rows+[rows[0]]))
        self.assertIsNone(build(detail,identity,{**p,"rows":[[*rows[0][:3],1,""],rows[1]]},gem,"b"*40))

class ProspectiveValidationTests(unittest.TestCase):
    def test_forward_registration_and_first_observation(self):
        from agent_evidence_prospective_v199 import build,observe,window
        from datetime import timedelta
        q={"nav_date":"2026-12-12","run_id":"10","run_attempt":1,"trial_key":"a"*64,"input_sha256":"b"*64,"commit":"c"*40,
            "scores":[{"engine":"RULE_V3","focus_ids":["EFF_SHARPE"]},{"engine":"CRO_V192","focus_ids":["ALOC_BAND_BREACH_COUNT"]}]}
        d={"nav_date":q["nav_date"],"health":{}}
        stamp="2026-12-12T14:00:00+00:00"
        v=build(d,q,[],stamp,q)
        self.assertEqual(v["cohort_count"],1)
        self.assertEqual(v["windows"][0]["anchor_date"],"2026-12-19")
        self.assertEqual(v["windows"][0]["end_date"],"2027-01-16")
        self.assertEqual(v["windows"][0]["earliest_review"],"2027-01-24")
        self.assertTrue(all(x["status"]=="PENDING" for x in v["windows"]))
        self.assertFalse(v["ranking_permission"])
        history=[{"run_id":"10","run_attempt":1,"finished_at":stamp,"prospective_v199":v}]
        q2={**q,"run_id":"11","run_attempt":1}
        repeat=build(d,q2,history,"2026-12-13T10:00:00+00:00",q2)
        self.assertIsNone(repeat["registration"])
        self.assertEqual(repeat["cohort_count"],1)
        q3={**q,"nav_date":"2027-01-23","run_id":"12"}
        a,e=window(stamp,4)
        d3={"nav_date":q3["nav_date"],"health":{"nav_research_lanes":{"rows":[[str(a+timedelta(weeks=i)),.01] for i in range(1,5)]}}}
        at="2027-01-24T10:00:00+00:00"
        mature=build(d3,q3,history,at,q3)
        self.assertEqual(len(mature["new_observations"]),1)
        z=mature["new_observations"][0]
        self.assertAlmostEqual(z["actual_linked_dietz_pct"],100*(1.01**4-1),places=7)
        self.assertEqual(z["status"],"OBSERVED_CERTIFIED_CONTEXT")
        self.assertEqual(observe(v["registration"],4,{"health":{}},at)["status"],"MATURE_WAITING_CERTIFIED_PANEL")
        history.append({"run_id":"12","run_attempt":1,"finished_at":at,"prospective_v199":mature})
        q4={**q3,"run_id":"13"}
        later=build(d3,q4,history,"2027-01-25T10:00:00+00:00",q4)
        self.assertEqual(later["new_observations"],[])
        self.assertEqual(later["windows"][0]["observed_at"],at)
        self.assertEqual(later["engine_oos_performance"],"NOT_IDENTIFIED_NO_COMPARABLE_ACTIONS")
        self.assertIsNone(build(d,q,[],"2026-12-15T00:00:00+00:00",q)["registration"])

class AutonomousGuardTests(unittest.TestCase):
    def test_dry_only_weekly_and_fail_closed(self):
        from datetime import datetime
        from agent_evidence_autonomous_guard_v1910 import slot,guard_mode,build_guard,auto_failure
        self.assertEqual(slot(datetime.fromisoformat("2026-12-11T16:01:00+00:00")),"2026-12-12")
        self.assertEqual(slot(datetime.fromisoformat("2026-12-13T15:59:00+00:00")),"2026-12-12")
        self.assertIsNone(slot(datetime.fromisoformat("2026-12-13T16:00:00+00:00")))
        self.assertEqual(guard_mode("workflow_run","DRY_RUN",False),"workflow_run")
        for mode,refresh in [("LIVE",False),("DRY_RUN",True)]:
            with self.assertRaisesRegex(ValueError,"AUTOMATIC_DRY_ONLY"):
                guard_mode("schedule",mode,refresh)
        row={"run_id":"12","run_attempt":1,"status":"PASS","reason":"SHADOW_DRY_RUN_PASS",
            "health":{"nav_date":"2026-12-12","gate":"ELIGIBLE"}}
        g=build_guard(row,"schedule","2026-12-12")
        self.assertEqual(g["status"],"PARTIAL_RESEARCH_RECEIPT")
        self.assertTrue(auto_failure("schedule",g))
        self.assertFalse(auto_failure("manual",g))
        row["research_detail_v191"]={"health":{k:{} for k in ["nav_sample_audit","nav_research_lanes","cash_reconciliation","nav_remediation"]}}
        for k in ("stat_uncertainty_v197","decision_quality_v198","prospective_v199"):row[k]={}
        g=build_guard(row,"workflow_run","2026-12-12")
        self.assertEqual(g["status"],"COMPLETE_RESEARCH_RECEIPT")
        self.assertFalse(auto_failure("workflow_run",g))
        self.assertFalse(g["provider_permission"])
        self.assertFalse(g["automatic_retry_permission"])
        self.assertEqual(build_guard(row,"manual",None)["status"],"STALE_OR_OUTSIDE_WINDOW")
        row["status"]="FAILED";row["reason"]="WORKER_TIMEOUT"
        self.assertEqual(build_guard(row,"workflow_run","2026-12-12")["status"],"WORKER_FAILED_OR_BLOCKED")

class SystemSafetyAcceptanceV1912(unittest.TestCase):
    """Offline negative cases; not a substitute for production RLS or event acceptance."""
    def setUp(self):
        from agent_evidence_autonomous_guard_v1910 import build_guard, auto_failure
        self.build=build_guard
        self.failure=auto_failure
        self.week="2026-12-12"
        self.row={"run_id":"12","run_attempt":1,"status":"PASS","reason":"SHADOW_DRY_RUN_PASS",
                  "health":{"nav_date":self.week,"gate":"ELIGIBLE"},
                  "research_detail_v191":{"health":{k:{} for k in ("nav_sample_audit","nav_research_lanes","cash_reconciliation","nav_remediation")}},
                  **{k:{} for k in ("stat_uncertainty_v197","decision_quality_v198","prospective_v199")}}
    def test_all_modules_required_and_permissions_never_promoted(self):
        from copy import deepcopy
        from agent_evidence_autonomous_guard_v1910 import DETAIL_MODULES, ROW_MODULES
        for key in ("research_detail_v191",*DETAIL_MODULES.values(),*ROW_MODULES.values()):
            with self.subTest(key=key):
                r=deepcopy(self.row)
                if key in DETAIL_MODULES.values(): del r["research_detail_v191"]["health"][key]
                else: del r[key]
                g=self.build(r,"workflow_run",self.week)
                self.assertEqual(g["status"],"PARTIAL_RESEARCH_RECEIPT")
                self.assertTrue(self.failure("workflow_run",g))
                self.assertTrue(g["research_only"])
                for permission in ("execution_permission","ranking_permission","ledger_write_permission","pit_permission","provider_permission","automatic_retry_permission"):
                    self.assertIs(g[permission],False)
    def test_stale_and_worker_failure_never_auto_pass(self):
        from copy import deepcopy
        for status,nav,gate,expected in (
            ("PASS","2026-12-05","ELIGIBLE","STALE_OR_OUTSIDE_WINDOW"),
            ("PASS",self.week,"BLOCKED","STALE_OR_OUTSIDE_WINDOW"),
            ("FAILED",self.week,"ELIGIBLE","WORKER_FAILED_OR_BLOCKED"),
            ("BLOCKED",self.week,"ELIGIBLE","WORKER_FAILED_OR_BLOCKED"),
            ("SKIPPED",self.week,"ELIGIBLE","WORKER_SKIPPED_OR_WAITING")):
            with self.subTest(status=status,nav=nav,gate=gate):
                r=deepcopy(self.row)
                r["status"]=status
                r["health"]={"nav_date":nav,"gate":gate}
                for trigger in ("workflow_run","schedule"):
                    g=self.build(r,trigger,self.week)
                    self.assertEqual(g["status"],expected)
                    self.assertTrue(self.failure(trigger,g))
    def test_claim_duplicate_and_unconfirmed_write(self):
        from agent_evidence_autonomous_guard_v1910 import claim_slot
        client=Mock()
        table=client.table.return_value
        read=table.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute
        write=table.insert.return_value.execute
        ident={"run_id":"12","run_attempt":1}
        read.return_value.data=[ident]
        self.assertFalse(claim_slot(client,"owner",ident,"schedule",self.week))
        table.insert.assert_not_called()
        read.return_value.data=[]
        write.return_value.data=[]
        with self.assertRaisesRegex(RuntimeError,"AUTO_CLAIM_UNCONFIRMED"):
            claim_slot(client,"owner",ident,"schedule",self.week)
        read.return_value.data=[ident,ident]
        with self.assertRaisesRegex(RuntimeError,"AUTO_CLAIM_READ"):
            claim_slot(client,"owner",ident,"schedule",self.week)
    def test_claim_read_failure_does_not_insert(self):
        from agent_evidence_autonomous_guard_v1910 import claim_slot
        client=Mock()
        table=client.table.return_value
        table.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.side_effect=RuntimeError("offline")
        with self.assertRaisesRegex(RuntimeError,"offline"):
            claim_slot(client,"owner",{"run_id":"12","run_attempt":1},"workflow_run",self.week)
        table.insert.assert_not_called()

class AutonomousFaultInjectionV1912(unittest.TestCase):
    def test_claim_conflict_and_insert_failure_propagate_without_retry(self):
        from agent_evidence_autonomous_guard_v1910 import claim_slot
        for error in (RuntimeError("unique_violation"),TimeoutError("database unavailable")):
            with self.subTest(error=type(error).__name__):
                client=Mock()
                table=client.table.return_value
                table.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value.data=[]
                insert=table.insert.return_value.execute
                insert.side_effect=error
                with self.assertRaises(type(error)):
                    claim_slot(client,"owner",{"run_id":"12","run_attempt":1},"workflow_run","2026-12-12")
                self.assertEqual(insert.call_count,1)
    def test_auto_events_reject_live_or_refresh_before_worker(self):
        from agent_evidence_autonomous_guard_v1910 import guard_mode
        for event in ("schedule","workflow_run"):
            for mode,refresh in (("LIVE",False),("LIVE",True),("DRY_RUN",True)):
                with self.subTest(event=event,mode=mode,refresh=refresh):
                    with self.assertRaisesRegex(ValueError,"AUTOMATIC_DRY_ONLY"):
                        guard_mode(event,mode,refresh)

class ReleaseGateRC2Tests(unittest.TestCase):
    def test_attestation_fail_closed_and_no_release_authority(self):
        from agent_release_gate_v200_rc2 import evaluate,GATES
        from copy import deepcopy
        sha="a"*40
        m={"version":"AGENT_2.0.0_RC2","commit":sha,"research_only":True,
           **{k:False for k in ("execution_permission","ranking_permission","ledger_write_permission","pit_permission","provider_permission")},
           "gates":{k:{"status":"PASS","reference":"reviewed test evidence","reviewed":True} for k in GATES}}
        report=evaluate(m,sha)
        self.assertEqual(report["status"],"READY_FOR_MANUAL_REVIEW")
        self.assertFalse(report["release_authorized"])
        for gate in GATES:
            for change,expected in (({"reference":""},"PENDING"),({"reviewed":False},"PENDING"),({"status":"FAIL"},"BLOCKED")):
                bad=deepcopy(m);bad["gates"][gate].update(change)
                self.assertEqual(evaluate(bad,sha)["status"],expected)
        with self.assertRaisesRegex(ValueError,"COMMIT_MISMATCH"):
            evaluate(m,"b"*40)
        for key in ("execution_permission","ranking_permission","ledger_write_permission","pit_permission","provider_permission"):
            with self.assertRaisesRegex(ValueError,"PERMISSION_MISMATCH"):
                evaluate({**m,key:True},sha)
    def test_saved_provider_read_failure_is_not_a_provider_call(self):
        from agent_evidence_decision_quality_v198 import gemini_saved
        client=Mock()
        client.table.side_effect=ConnectionError("unavailable")
        self.assertEqual(gemini_saved(client,"owner",{"nav_date":"2026-12-12"}),{"status":"READ_UNCONFIRMED"})
        self.assertEqual(client.table.call_count,1)
    def test_duplicate_event_stops_before_worker(self):
        import agent_research_telemetry_v1861 as telemetry
        from unittest.mock import MagicMock
        client=MagicMock()
        client.table.return_value.select.return_value.eq.return_value=client.table.return_value.select.return_value
        client.table.return_value.select.return_value.limit.return_value.execute.return_value.data=[]
        env={"CRO_COUNTERFACTUAL_OWNER_UID":"11111111-1111-4111-8111-111111111111",
             "GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1","GITHUB_EVENT_NAME":"workflow_run",
             "AGENT_SHADOW_DRY_RUN":"true","AGENT_SHADOW_REFRESH_SOURCES":"false",
             "SUPABASE_URL":"https://example.invalid","SUPABASE_SERVICE_ROLE_KEY":"test-only"}
        with patch.dict(os.environ,env,clear=True),patch.dict(sys.modules,{"supabase":SimpleNamespace(create_client=Mock(return_value=client))}), \
             patch("agent_evidence_autonomous_guard_v1910.slot",return_value="2026-12-12"), \
             patch("agent_evidence_autonomous_guard_v1910.claim_slot",return_value=False), \
             patch.object(telemetry.subprocess,"run") as worker:
            self.assertEqual(telemetry.main("SHADOW"),0)
            worker.assert_not_called()
            client.table.return_value.insert.assert_not_called()

if __name__=="__main__":unittest.main()

import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_production_diagnostics import endpoint_diagnostics,fund_diagnostics,fund_execution_gate,quality_comparison,benchmark_trade_diagnostics,trading_outcome_diagnostics,nav_quality_cohorts

class ProductionDiagnostics(unittest.TestCase):
    def test_endpoint_capture_and_missing_capture(self):
        a,b=pd.Timestamp("2026-07-25"),pd.Timestamp("2026-08-01")
        tx=[{"date":a,"qty":2,"flow":-200,"ticker":"T","type":"buy"},
            {"date":a,"qty":0,"flow":1000,"ticker":"","type":"deposit"}]
        market={"assets":{"T":{"price":pd.Series([100.,150.],index=[a,b]),"splits":[],"foreign":False}}}
        bridge={"illustrative":{"periods":[{"status":"RECONCILED_RESEARCH_ONLY","start":str(a.date()),"end":str(b.date()),"start_gap_twd":0.,"end_gap_twd":50.}]}}
        captured={str(b.date()):{"holdings":{"T":{"market_value_twd":350.,"shares":2.}},"cash_twd":800.,"nav":1150.}}
        r=endpoint_diagnostics({a:1000.,b:1150.},tx,market,captured,bridge)
        self.assertEqual(r["rows"][0]["capture_status"],"NO_VALID_CAPTURE")
        self.assertEqual(r["rows"][1]["status"],"BF_ENDPOINT_MATCH")
        self.assertAlmostEqual(r["rows"][1]["holdings"][0]["captured_minus_model_twd"],50.)
        self.assertAlmostEqual(r["rows"][1]["unallocated_gap_twd"],0.)
        self.assertAlmostEqual(r["largest_changes"][0]["gap_change_twd"],50.)
        market["assets"]["T"]["price"]=pd.Series(dtype=float)
        r=endpoint_diagnostics({a:1000.,b:1150.},tx,market,captured,bridge)
        self.assertTrue(all(z["status"]=="UNAVAILABLE" for z in r["rows"]))
    def test_fund_legacy_preserved(self):
        e={"ticker":"F","date":"2026-05-27","side":"sell","cashflow_twd":100.,"shares":-2.,
           "marked_notional_twd":300.,"execution_vs_close_twd":-200.}
        r=fund_diagnostics({"events":[e,dict(e,ticker="S",execution_vs_close_twd=3.)]},{"assets":{"F":{"fund":True}}})
        self.assertEqual(r["events"][0]["status"],"REVIEW_REQUIRED")
        self.assertEqual(r["events"][0]["implied_net_unit_price_twd"],50.)
        self.assertEqual(r["fund_legacy_difference_twd"],-200.)
        self.assertEqual(r["nonfund_legacy_difference_twd"],3.)
    def test_quality_scope_and_missing_previous(self):
        gate={"basis":"price","limits":{},"periods":[{"start":"a","end":"b","status":"REVIEW_REQUIRED","reasons":["NAV_GAP"]}]}
        old={"attribution_quality_gate":dict(gate,periods=[{"start":"a","end":"b","status":"RESEARCH_SCREEN_PASS","reasons":[]}]),
             "production_diagnostics":{"quality_regression":{"current_scope":{"x":1}}}}
        self.assertEqual(quality_comparison(None,gate,{},True,{"x":1})["status"],"NO_PREVIOUS_REPORT")
        r=quality_comparison(old,gate,{},True,{"x":1})
        self.assertEqual(r["status"],"MATCHED_INPUT_SCOPE_COMPARISON")
        self.assertEqual(r["transitions"][0]["current_reasons"],["NAV_GAP"])
        self.assertEqual(quality_comparison(old,gate,{},True,{"x":2})["status"],"DESCRIPTIVE_ONLY_INPUT_OR_SCOPE_UNVERIFIED")
    def test_relative_trading_signed_and_cutoff(self):
        a,b=pd.Timestamp("2026-07-01"),pd.Timestamp("2026-07-08")
        px=pd.Series([100.,110.],index=[a,b]);proxy=pd.Series([100.,105.],index=[a,b])
        fx=pd.Series([30.,30.],index=[a,b])
        market={"assets":{"T":{"bucket":"crypto","price":px,"foreign":True}}}
        cfg={"illustrative_policy":{"proxies":{"crypto":"BTC-USD"},"currency":{"crypto":"USD"}}}
        e={"ticker":"T","date":str(a.date()),"side":"buy","horizons":{"7":{"status":"RESEARCH_ONLY","end":str(b.date())},"28":{"status":"NOT_MATURED","end":"2026-07-29"}}}
        r=benchmark_trade_diagnostics({"events":[e,dict(e,side="sell")]},market,({"crypto":proxy},fx),cfg,{a:100.,b:100.})
        self.assertAlmostEqual(r["events"][0]["directional_excess_pp"],5.)
        self.assertAlmostEqual(r["events"][2]["directional_excess_pp"],-5.)
        self.assertEqual(r["events"][1]["status"],"NOT_MATURED")
        r=benchmark_trade_diagnostics({"events":[e]},market,({"crypto":proxy},fx),cfg,{a:100.})
        self.assertEqual(r["events"][0]["status"],"UNAVAILABLE")


    def test_fund_gate_partitions_and_closed_cycle(self):
        start,end=pd.Timestamp("2026-04-11"),pd.Timestamp("2026-11-28")
        def event(t,diff,status="MARKED_LEGACY_BASIS"):
            return {"ticker":t,"date":"2026-05-27","side":"sell","cashflow_twd":10396.,"status":status,"execution_vs_close_twd":diff}
        events=[event("統一奔騰",-18590.96),event("F",.5),event("ETF",-743.),event("UNKNOWN",10.),event("F2",None,"UNAVAILABLE")]
        market={"assets":{"ETF":{"instrument_id":"ETF","fund":False},"F":{"fund":True}}}
        categories={"統一奔騰":"基金","F":"基金","F2":"基金","ETF":"美股"}
        def tx(t,date,qty,flow,side):
            return {"ticker":t,"date":pd.Timestamp(date),"qty":qty,"flow":flow,"type":side}
        ledger=[tx("統一奔騰","2026-01-01",36.34,-8000.,"buy"),tx("統一奔騰","2026-05-27",-36.34,10396.,"sell"),
                tx("F","2026-05-01",1.,-50.,"buy"),tx("F","2026-12-01",-1.,80.,"sell"),
                tx("F2","2026-06-01",-1.,80.,"sell")]
        w={"start":str(start.date()),"end":str(end.date()),"marked_execution_twd":-19323.46,"trade_count":5,"marked_count":4}
        trading={"events":events,"windows":{"SI":w}}
        r=fund_execution_gate(trading,market,categories,ledger,end)
        g=r["windows"]["SI"]
        self.assertEqual(g["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertAlmostEqual(g["lanes"]["NONFUND_LEGACY"]["net_twd"],-743.)
        self.assertEqual(g["lanes"]["UNVERIFIED_FUND_EXECUTION"]["events"],3)
        self.assertEqual(g["lanes"]["UNVERIFIED_FUND_EXECUTION"]["marked"],2)
        self.assertAlmostEqual(g["lanes"]["UNVERIFIED_FUND_EXECUTION"]["net_twd"],-18590.46)
        self.assertEqual(g["lanes"]["UNCLASSIFIED"]["net_twd"],10.)
        self.assertAlmostEqual(g["legacy_marked_error_twd"],0.)
        self.assertEqual(len(r["fund_events"]),3)
        self.assertTrue(all(x["status"]=="UNVERIFIED_FUND_EXECUTION" for x in r["fund_events"]))
        cycles={x["ticker"]:x for x in r["closed_fund_cycles"]}
        self.assertEqual(cycles["統一奔騰"]["net_trade_cash_twd"],2396.)
        self.assertEqual(cycles["F"]["status"],"OPEN_CYCLE")
        self.assertIsNone(cycles["F"]["net_trade_cash_twd"])
        self.assertEqual(cycles["F2"]["status"],"UNVERIFIED_INVENTORY")
        self.assertEqual(trading["events"][0]["execution_vs_close_twd"],-18590.96)
        self.assertEqual(ledger[0]["qty"],36.34)
        w["marked_execution_twd"]=0.
        self.assertEqual(fund_execution_gate(trading,market,categories,ledger,end)["status"],"IDENTITY_FAIL")

    def test_fund_gate_no_marks_is_not_zero(self):
        end=pd.Timestamp("2026-11-28")
        e={"ticker":"統一奔騰","date":"2026-05-27","side":"sell","cashflow_twd":100.,"status":"UNAVAILABLE"}
        w={"start":"2026-04-11","end":"2026-11-28","marked_execution_twd":0.,"trade_count":1,"marked_count":0}
        r=fund_execution_gate({"events":[e],"windows":{"SI":w}},{"assets":{}},{"統一奔騰":"基金"},[],end)
        self.assertEqual(r["status"],"NO_MARKED_EVENTS")
        self.assertIsNone(r["windows"]["SI"]["original_marked_events"]["net_twd"])
        self.assertIsNone(r["windows"]["SI"]["lanes"]["NONFUND_LEGACY"]["net_twd"])


    def test_trade_outcomes_identity_not_inferred_from_zero(self):
        cfg={"illustrative_policy":{"proxies":{"global_equity":"VT"},"currency":{"global_equity":"USD"}}}
        def asset(symbol,currency="USD"):
            return {"instrument_id":symbol,"currency":currency,"bucket":"global_equity"}
        market={"assets":{"S":asset("VT"),"D":asset("VOO"),"C":asset("VT","TWD"),"U":asset(None)}}
        def e(t,v,status="RESEARCH_ONLY"):
            return {"ticker":t,"date":"2026-07-01","side":"buy","days":7,"end":"2026-07-08","status":status,"directional_excess_pp":v}
        events=[e("S",0.),e("S",.02),e("D",0.),e("D",2.),e("D",-1.),e("D",1e-7),e("C",1.),e("U",-1.),e("D",None,"NOT_MATURED")]
        r=trading_outcome_diagnostics({"events":events},market,cfg)
        a=r["stats"][0]
        self.assertEqual(a["all"]["valid"],8)
        self.assertEqual(a["all"]["positive"],3)
        self.assertEqual(a["all"]["negative"],2)
        self.assertEqual(a["all"]["flat"],3)
        self.assertEqual(a["same_proxy"]["valid"],2)
        self.assertEqual(a["self_match_disagreements"],1)
        self.assertEqual(a["distinct_proxy"]["valid"],4)
        self.assertEqual(a["distinct_proxy"]["flat"],2)
        self.assertEqual(a["distinct_proxy"]["positive_nonflat_pct"],50.)
        self.assertEqual(a["unknown_identity"]["valid"],2)
        self.assertEqual(r["events"][1]["directional_excess_pp"],.02)
        self.assertEqual(r["events"][2]["identity_status"],"DISTINCT_PROXY_SYMBOL")
        self.assertEqual(r["events"][6]["identity_status"],"IDENTITY_CONFLICT")
        self.assertIsNone(r["stats"][3]["all"]["positive_pct"])
        self.assertEqual(events[1]["directional_excess_pp"],.02)

    def test_nav_cohorts_same_weekly_sample_and_no_link_across_gaps(self):
        from performance_active_risk import risk_stats
        rows=[];periods=[]
        for i,a in enumerate(pd.date_range("2026-01-03",periods=31,freq="W-SAT")):
            b=a+pd.Timedelta(days=7)
            p=float(i%5)-1.;br=.5
            r={"start":str(a.date()),"end":str(b.date()),"portfolio_return_pct":p,"benchmark_return_pct":br,"active_return_pp":p-br,
               "bf_status":"UNAVAILABLE" if i==15 else "MATCHED_RESEARCH_ONLY","screen_pass":i%2==0}
            rows.append(r)
            periods.append({"start":r["start"],"end":r["end"],"bf_quality":{"reasons":[] if i%2==0 else ["NAV_GAP"],"max_nav_gap_pct":.2 if i%2==0 else 2.}})
        bf=[x for x in rows if x["bf_status"]=="MATCHED_RESEARCH_ONLY"]
        passed=[x for x in bf if x["screen_pass"]]
        lane={"weekly_rows":rows,"full":risk_stats(rows),"bf_matched":risk_stats(bf),"screen_pass":risk_stats(passed),"skipped_weeks":[]}
        r=nav_quality_cohorts({"illustrative":lane},{"illustrative":{"periods":periods}})["illustrative"]
        self.assertEqual(r["full"]["sample_count"],31)
        self.assertAlmostEqual(r["full"]["tracking_error_annual_pct"],lane["full"]["tracking_error_annual_pct"])
        self.assertIsNotNone(r["full"]["portfolio_vol_annual_pct"])
        self.assertEqual(r["cohorts"]["screen_pass"]["sample_count"],16)
        self.assertEqual(r["cohorts"]["bf_review"]["sample_count"],14)
        self.assertEqual(r["cohorts"]["no_matched_bf"]["sample_count"],1)
        self.assertIsNone(r["cohorts"]["screen_pass"]["tracking_error_annual_pct"])
        self.assertIsNone(r["cohorts"]["screen_pass"]["portfolio_vol_annual_pct"])
        self.assertIsNotNone(r["cohorts"]["screen_pass"]["mean_active_weekly_pp"])
        self.assertEqual(len(r["cohorts"]["screen_pass"]["segments"]),16)
        self.assertAlmostEqual(r["mean_identity_error_pp"],0.)
        self.assertEqual(r["reason_week_counts"]["NO_COMPLETE_MATCHED_BF"],1)
        bad=dict(lane,full=dict(lane["full"],tracking_error_annual_pct=999.))
        with self.assertRaises(ValueError):nav_quality_cohorts({"illustrative":bad},{})
        empty={"weekly_rows":[],"full":risk_stats([]),"bf_matched":risk_stats([]),"screen_pass":risk_stats([])}
        z=nav_quality_cohorts({"approved":empty},{})["approved"]
        self.assertEqual(z["status"],"INSUFFICIENT_SAMPLE")
        self.assertIsNone(z["screen_pass_share_pct"])


class ValuationReconciliation49(unittest.TestCase):
    def test_exact_date_replay_and_no_mutation(self):
        import copy
        import pandas as pd
        from performance_valuation_reconciliation import compare_endpoint
        h={"ticker":"A","shares":2.,"native_price":12.,"fx_to_twd":30.,"market_value_twd":720.,
           "quote_date":"2026-12-05","fx_quote_date":"2026-12-05","source":"historical"}
        c={"capture_mode":"automated_completed_daily_marks","quote_dates_verified":True,"fallback_count":0,
           "cash_twd":100.,"nav":760.,"fx_quote_date":"2026-12-04","holdings":{"A":{"shares":2.,
           "native_price":11.,"fx_to_twd":30.,"market_value_twd":660.,"quote_as_of":"2026-12-04","currency":"USD"}}}
        e={"date":"2026-12-05","status":"RECONSTRUCTED","missing":[],"holdings":[h],
           "ledger_implied_cash_twd":100.,"recorded_nav_twd":760.,"complete_endpoint_gap_twd":-60.}
        market={"assets":{"A":{"foreign":True,"price":pd.Series([11.,12.],index=pd.to_datetime(["2026-12-04","2026-12-05"]))}},
                "fx":pd.Series([30.],index=pd.to_datetime(["2026-12-04"]))}
        old=copy.deepcopy(e)
        out=compare_endpoint(e,c,market)
        self.assertEqual(out["status"],"RECONCILED_RESEARCH_ONLY")
        self.assertEqual(out["effects"]["price_effect_twd"],-60.)
        self.assertEqual(out["aligned_gap_twd"],0.)
        self.assertEqual(e,old)
        c["holdings"]["A"]["quote_as_of"]="2026-12-03"
        self.assertEqual(compare_endpoint(e,c,market)["replay_status"],"INCOMPLETE_REPLAY")
        c["holdings"]["A"]["shares"]=3.
        out=compare_endpoint(e,c,market)
        self.assertEqual(out["rows"][0]["status"],"HOLDING_BASIS_UNVERIFIED")
        self.assertEqual(out["effects"]["unallocated_twd"],-60.)
        self.assertEqual(compare_endpoint(e,None,market)["status"],"NO_VALID_AUTOMATED_CAPTURE")

class CutoffAudit49(unittest.TestCase):
    def test_pnl_endpoint_override(self):
        from build_performance_attribution import asset_pnl
        a,b=pd.Timestamp("2026-11-28"),pd.Timestamp("2026-12-05")
        px=pd.Series([10.,9.,8.,7.],index=pd.to_datetime(["2026-11-27","2026-11-28","2026-12-04","2026-12-05"]))
        tx=[{"date":a,"ticker":"A","qty":2.,"flow":-20.}]
        original=asset_pnl("A",tx,a,b,px,None,False,[])
        corrected=asset_pnl("A",tx,a,b,px,None,False,[],endpoint_quotes={a:(10.,1.),b:(8.,1.)})
        self.assertEqual(original["opening_mv_twd"],18.)
        self.assertEqual(corrected["opening_mv_twd"],20.)
        self.assertEqual(corrected["closing_mv_twd"],16.)
        self.assertEqual(corrected["pnl_twd"],-4.)
        self.assertEqual(corrected["identity_error_twd"],0.)
        self.assertEqual(px.loc[a],9.)
    def test_verified_chart_retry(self):
        from performance_market_data import verified_chart
        px=pd.Series([10.],index=pd.to_datetime(["2026-12-04"]))
        with patch("performance_market_data.yahoo_chart",side_effect=[ValueError("wrong symbol"),(px,{},"USD")]) as f:
            result=verified_chart("VT",px.index[0],expected_currency="USD")
            self.assertEqual(f.call_count,2)
            self.assertEqual(f.call_args.kwargs["host"],"query2.finance.yahoo.com")
            self.assertEqual(result[2],"USD")
        with patch("performance_market_data.yahoo_chart",return_value=(px,{},"TWD")):
            with self.assertRaises(ValueError):verified_chart("VT",px.index[0],expected_currency="USD")
    def test_source_guard_same_input(self):
        from performance_cutoff_audit import source_guard
        d=pd.Timestamp("2026-12-05")
        previous={"nav_as_of":str(d.date()),"production_diagnostics":{"source_fingerprint":"same"},
                  "attribution_quality_gate":{"eligible_intervals":32},"actual_portfolio_reconciliation":{"residual_localization":{"complete_intervals":35}},
                  "actual_portfolio_audit":{"modules":{"risk":{"lookthrough_unmapped_pct":42.}}}}
        r=source_guard(previous,"same",{d:100.},{"windows":{},"modules":{"risk":{"lookthrough_unmapped_pct":54.}}},
                       {"residual_localization":{"complete_intervals":8}},{"eligible_intervals":0},{"status":"BENCHMARK_UNAVAILABLE"},{"assets":{}},{})
        self.assertEqual(r["status"],"SOURCE_REGRESSION")
        self.assertEqual(len(r["regressions"]),3)
        self.assertFalse(r["source_promotion_allowed"])
        r=source_guard(previous,"different",{d:100.},{},{},{},{"status":"BENCHMARK_UNAVAILABLE"},{"assets":{}},{})
        self.assertEqual(r["status"],"SOURCE_ALERT")
        self.assertIsNone(r["baseline"])

class CutoffGovernance4913(unittest.TestCase):
    def test_cutoff_lane_keeps_original_and_policy_scope(self):
        from performance_cutoff_governance import cutoff_attribution
        a,b=pd.Timestamp("2026-11-28"),pd.Timestamp("2026-12-05")
        s,e=str(a.date()),str(b.date());nav={a:100.,b:99.}
        cap={s:{"nav":100.,"cash_twd":0.,"cutoff_date":"2026-11-27"},e:{"nav":99.,"cash_twd":0.,"cutoff_date":"2026-12-04"}}
        v={"endpoints":[{"date":k,"replay_status":"ALIGNED_RESEARCH_ONLY","aligned_gap_twd":0.,"rows":[{"remaining_capture_difference_twd":0.}]} for k in (s,e)]}
        co={"validated_pair_pnl":[{"start":s,"end":e,"status":"RECONCILED_RESEARCH_ONLY","material":False,"aligned_residual_twd":0.}]}
        cfg={"weights":{"cash":1.}}
        bf={"benchmark":cfg,"periods":[{"start":s,"end":e,"portfolio_return_pct":-1.,"benchmark_return_pct":0.,"allocation_pp":0.,"selection_pp":-1.,"interaction_pp":0.,"rows":[]}]}
        legacy={"benchmark":cfg,"periods":[{"start":s,"end":e,"portfolio_return_pct":-1.,"benchmark_return_pct":0.,"active_return_pp":-1.,"start_nav_gap_twd":0.,"end_nav_gap_twd":0.,"effects_pp":{"selection":0.,"nav_bridge":-1.}}]}
        r=cutoff_attribution(nav,[],cap,bf,legacy,{"benchmark":{"effective_date":"2026-12-03"}},None,v,co)
        self.assertEqual(r["price"]["screen_pass_intervals"],1)
        self.assertEqual(r["price"]["periods"][0]["legacy_comparison"]["quality"]["status"],"REVIEW_REQUIRED")
        self.assertEqual(r["adjusted"]["status"],"WAITING_POLICY_EFFECTIVE_HISTORY")
        self.assertEqual(legacy["periods"][0]["effects_pp"]["nav_bridge"],-1.)
        co["validated_pair_pnl"][0]["material"]=True
        r=cutoff_attribution(nav,[],cap,bf,legacy,{},None,v,co)
        self.assertEqual(r["price"]["eligible_intervals"],1)
        self.assertEqual(r["price"]["screen_pass_intervals"],0)
        self.assertIn("MATERIAL_UNEXPLAINED_PNL",r["price"]["periods"][0]["quality"]["reasons"])
        r=cutoff_attribution(nav,[{"date":b}],cap,bf,legacy,{},None,v,co)
        self.assertEqual(r["price"]["eligible_intervals"],0)
    def test_persistent_watermark_and_absolute_alert(self):
        from performance_cutoff_governance import persistent_source_guard
        a,b=pd.Timestamp("2026-11-28"),pd.Timestamp("2026-12-05");nav={a:100.,b:99.}
        def run(prev,unmapped,n,fp="same"):
            audit={"modules":{"risk":{"lookthrough_unmapped_pct":unmapped},"price_benchmark":{"eligible_intervals":n}},"windows":{}}
            recon={"residual_localization":{"complete_intervals":n}}
            gate={"eligible_intervals":n}
            result=persistent_source_guard(prev,fp,nav,audit,recon,gate,{"status":"OK_RESEARCH_ONLY"},{"assets":{}},{})
            audit["source_quality_guard"]=result
            return result,{"nav_as_of":str(b.date()),"production_diagnostics":{"source_fingerprint":fp},"actual_portfolio_audit":audit,"actual_portfolio_reconciliation":recon,"attribution_quality_gate":gate}
        r,prev=run({},5.,1)
        r,prev=run(prev,50.,0)
        self.assertEqual(r["status"],"SOURCE_REGRESSION")
        self.assertIn("LOOKTHROUGH_UNMAPPED_ABOVE_LIMIT",r["alerts"])
        r,prev=run(prev,50.,0)
        self.assertEqual(r["baseline"]["lookthrough_unmapped_pct"],5.)
        self.assertEqual(r["baseline"]["benchmark_eligible"],1)
        r,prev=run(prev,50.,0,"different")
        self.assertEqual(r["status"],"SOURCE_ALERT")
        r,prev=run(prev,50.,0)
        self.assertEqual(r["status"],"SOURCE_REGRESSION")
    def test_legacy_scenario_decomposition(self):
        from performance_cutoff_governance import legacy_residual_diagnostics
        from performance_actual_reconciliation import endpoint
        from build_performance_attribution import close
        a,b=pd.Timestamp("2026-11-28"),pd.Timestamp("2026-12-05");nav={a:100.,b:90.}
        tx=[{"date":a-pd.Timedelta(days=2),"ticker":"A","qty":2.,"flow":0.,"type":"buy"}]
        px=pd.Series([40.,45.,39.,40.],index=pd.to_datetime(["2026-11-27","2026-11-28","2026-12-04","2026-12-05"]))
        m={"assets":{"A":{"price":px,"foreign":False,"splits":[]}}};cats={"A":"台股"}
        A,B=[endpoint(nav,tx,cats,m,d,close) for d in (a,b)]
        c={"legacy_adjacent_sensitivity":[{"start":A["date"],"end":B["date"],"baseline_residual_twd":0.,"scenario_residual_twd":-8.}]}
        r=legacy_residual_diagnostics(nav,tx,cats,m,{"residual_localization":{"endpoints":[A,B]}},c,close)
        self.assertEqual(r["rows"][0]["status"],"UNRESOLVED_RESEARCH_ONLY")
        self.assertEqual(r["rows"][0]["cutoff_effect_twd"],-8.)
        self.assertEqual(r["rows"][0]["identity_error_twd"],0.)

class AUDTCloseout4918(unittest.TestCase):
    def test_strict_observation_timestamp(self):
        from tempfile import TemporaryDirectory
        from datetime import datetime
        import json
        from performance_audt_closeout import strict_snapshot_report
        a=pd.Timestamp("2026-12-05")
        def snapshot(t,asof,ts):
            return {"fund":t,"as_of":asof,"fetched_at":ts,"source":"fixture","source_quality":"OFFICIAL_DAILY",
                    "lookthrough_mode":"EQUITY_LOOKTHROUGH","holdings":[{"ticker":"A","asset_class":"equity","weight":1.,"id_type":"ISIN","id":"US0378331005"}]}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"latest";root.mkdir()
            for day,ts in (("2026-12-04","2026-12-04T22:00:00Z"),("2026-12-05","2026-12-05T21:00:00Z")):
                q=root.parent/"archive"/day;q.mkdir(parents=True)
                (q/"QQQ.json").write_text(json.dumps(snapshot("QQQ",day,ts)))
            ex={"as_of":"2026-12-05","basis":"VALID_AUTOMATED_CAPTURE","holdings":[{"ticker":"QQQ","weight":1.,"bucket":"global_equity","currency":"USD"}]}
            c={"2026-12-05":{"captured_at":"2026-12-05T18:41:00+08:00","capture_mode":"automated_completed_daily_marks","quote_dates_verified":True,"fallback_count":0}}
            r=strict_snapshot_report({a:100.},c,{"exposure":ex},root)
            q=next(x for x in r["strict_snapshot_selection"] if x["ticker"]=="QQQ")
            self.assertEqual(q["as_of"],"2026-12-04")
            self.assertEqual(r["strict_unmapped_pct"],0.)
            self.assertEqual(strict_snapshot_report({a:100.},{},{"exposure":ex},root)["status"],"UNAVAILABLE")

    def test_cash_deferral_does_not_change_two_interval_residual(self):
        from performance_audt_closeout import cash_settlement_report
        a,b,c=pd.to_datetime(["2026-07-25","2026-08-01","2026-08-08"])
        nav={a:100.,b:100.,c:60.}
        tx=[{"date":b,"type":"withdraw","flow":-40.,"ticker":"","qty":0.}]
        ep=[{"date":str(d.date()),"known_assets_twd":80.,"ledger_implied_cash_twd":v,
             "complete_endpoint_gap_twd":nav[d]-80.-v} for d,v in ((a,20.),(b,-20.),(c,-20.))]
        ps=[{"start":str(x.date()),"end":str(y.date()),"status":"REVIEW_REQUIRED","residual_twd":r} for x,y,r in ((a,b,40.),(b,c,-40.))]
        report=cash_settlement_report(nav,tx,{"residual_localization":{"endpoints":ep,"periods":ps}})
        r=report["rows"][0]
        self.assertEqual(r["identity_error_twd"],0.)
        self.assertEqual(r["external_flow_timing_scenarios"][0]["scenario_residual_twd"],0.)
        self.assertEqual(r["external_flow_timing_scenarios"][0]["next_interval_residual_twd"],0.)
        self.assertEqual(r["external_flow_timing_scenarios"][0]["two_interval_identity_error_twd"],0.)
        self.assertFalse(report["independent_settlement_evidence"])

    def test_anomaly_and_fingerprint_and_remediation(self):
        from performance_audt_closeout import historical_anomalies,capture_fingerprint_report,integrate_remediation
        from performance_pit_nav import ledger_fingerprint
        dates=list(pd.date_range("2026-01-01",periods=9));nav=dict.fromkeys(dates,1000.)
        eps=[{"date":str(d.date()),"complete_endpoint_gap_twd":v} for d,v in zip(dates,[1,2,3,4,5,6,7,8,100])]
        pit={"snapshots":[{"date":r["date"],"status":"LEGACY"} for r in eps]}
        r=historical_anomalies(nav,{"residual_localization":{"endpoints":eps}},pit)
        self.assertIn("ROBUST_GAP_OUTLIER",r["rows"][0]["flags"])
        d=dates[-1];k=str(d.date())
        v={"version":"v2","date":k,"captured_at":k+"T12:00:00+08:00","capture_mode":"automated_completed_daily_marks",
           "cutoff_date":str((d-pd.Timedelta(days=1)).date()),"ledger_count":0,"ledger_fingerprint":"wrong","quote_dates_verified":True,
           "quote_timestamps_verified":False,"cash_twd":0.,"holdings":[]}
        f=capture_fingerprint_report([{"date":k,"valuation":v}],[],{"snapshots":[{"date":k,"status":"INVALID"}]})
        self.assertEqual(f["rows"][0]["failed_or_unavailable_checks"],["ledger_fingerprint"])
        v["ledger_fingerprint"]=ledger_fingerprint([])
        f=capture_fingerprint_report([{"date":k,"valuation":v}],[],{"snapshots":[{"date":k,"status":"INVALID"}]})
        self.assertEqual(f["rows"][0]["status"],"REVIEW_REQUIRED")
        r=integrate_remediation({"remediation":{"cases":[{"scope":"PNL","route":"SOURCE","start":"a","end":"b"}]},
              "cutoff_audit":{"validated_pair_pnl":[{"start":"a","end":"b","status":"RECONCILED_RESEARCH_ONLY","material":False,"aligned_residual_twd":0.,"baseline_residual_twd":30.}]}})
        self.assertEqual(r["cases"][0]["resolution_state"],"RESEARCH_RECONCILED_LEGACY_OPEN")
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        self.assertEqual(r["closeout"]["legacy_open_count"],1)
        unavailable=integrate_remediation({"remediation":{"status":"UNAVAILABLE"}})
        self.assertEqual(unavailable["status"],"UNAVAILABLE")
        self.assertIsNone(unavailable["closeout"]["legacy_open_count"])

if __name__=="__main__":unittest.main()

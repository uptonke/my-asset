import json
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build_performance_attribution import asset_pnl,window_pnl,carino,parse_inputs,factor_report,FACTORS,ENGINE_VERSION

class AttributionTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b,self.c=pd.to_datetime(["2025-01-04","2025-01-08","2025-01-11"])
        self.price=pd.Series([10.,12.,11.],index=[self.a,self.b,self.c])
        self.fx=pd.Series([30.,32.,31.],index=[self.a,self.b,self.c])
        self.tx=[{"date":self.a,"ticker":"X","qty":10.,"flow":-3000.,"type":"buy"},
                 {"date":self.b,"ticker":"X","qty":-4.,"flow":1530.,"type":"sell"}]
    def test_trade_and_currency_identity(self):
        r=asset_pnl("X",self.tx,self.a,self.c,self.price,self.fx,True,[])
        self.assertAlmostEqual(r["pnl_twd"],6*11*31-3000+1530)
        self.assertAlmostEqual(sum(r[k] for k in ["price_twd","fx_twd","interaction_twd","execution_vs_close_twd"]),r["pnl_twd"])
        self.assertAlmostEqual(r["execution_vs_close_twd"],-6.)
    def test_split_blocks(self):
        with self.assertRaisesRegex(ValueError,"Split"):
            asset_pnl("X",self.tx,self.a,self.c,self.price,self.fx,True,[self.b])
    def test_missing_keeps_residual(self):
        nav={self.a:5000.,self.c:5500.}
        m={"assets":{},"fx":self.fx}
        r=window_pnl(nav,self.tx,{"X":"US"},m,self.a,self.c)
        self.assertEqual(r["status"],"PARTIAL")
        self.assertEqual(r["unexplained_twd"],500.)
        self.assertEqual(len(r["missing"]),1)
    def test_external_flow_not_pnl(self):
        tx=self.tx+[{"date":self.b,"ticker":"","qty":0.,"flow":1000.,"type":"deposit"}]
        m={"assets":{"X":{"price":self.price,"foreign":True,"splits":[],"bucket":"global_equity","source":"test"}},"fx":self.fx}
        r=window_pnl({self.a:5000.,self.c:6500.},tx,{"X":"US"},m,self.a,self.c)
        self.assertEqual(r["actual_pnl_twd"],500.)
        self.assertAlmostEqual(r["asset_pnl_twd"]+r["unexplained_twd"],500.)
    def test_carino_zero_and_compounding(self):
        r=np.array([.10,-.05,0.])
        c=np.array([[.07,.03],[-.02,-.03],[.01,-.01]])
        total,linked=carino(r,c)
        self.assertAlmostEqual(total,.045)
        self.assertAlmostEqual(linked.sum(),total)
        total,linked=carino([.25,-.2],[[.1,.15],[-.1,-.1]])
        self.assertAlmostEqual(total,0.)
        self.assertAlmostEqual(linked.sum(),0.)
        with self.assertRaises(ValueError):carino([.1],[[.05]])
    def test_factor_fit_and_link(self):
        rng=np.random.default_rng(123)
        n=65
        ends=pd.date_range("2024-01-13",periods=n,freq="7D")
        f=rng.normal(0,.02,(n,8));ru=.001+f@np.arange(1,9)/10+rng.normal(0,.001,n)
        fx=rng.normal(0,.005,n);rt=(1+ru)*(1+fx)-1
        p=pd.DataFrame(f,columns=FACTORS)
        p["start"]=ends-pd.Timedelta(days=7);p["end"]=ends;p["usd"]=ru;p["twd"]=rt;p["fx"]=fx;p["RF"]=.0005
        nav={d:100. for d in [p.iloc[0]["start"]]+list(ends)}
        result=factor_report(p,[],nav)
        self.assertEqual(result["status"],"OK")
        self.assertAlmostEqual(sum(result["windows"]["SI"]["contributions_pp"].values()),result["windows"]["SI"]["total_return_pct"])
        self.assertAlmostEqual(result["windows"]["1W"]["total_return_pct"],rt[-1]*100)
        p=p.drop(index=30)
        result=factor_report(p,[],nav)
        self.assertNotIn("SI",result["windows"])
    def test_changed_category_does_not_block_other_assets(self):
        row={"history_data":[{"date":"2025-01-01","assets":100},{"date":"2025-01-08","assets":110}],
             "ledger_data":[{"date":"2025-01-01","ticker":"X","type":"Buy","shares":1,"totalCashFlow":-10,"category":"TW"},
                            {"date":"2025-01-02","ticker":"X","type":"Buy","shares":1,"totalCashFlow":-10,"category":"US"}]}
        _,_,cats=parse_inputs(row)
        self.assertEqual(cats["X"],"__AMBIGUOUS__")
    def test_duplicate_nav_rejected(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            parse_inputs({"history_data":[{"date":"2025-01-01","assets":1},{"date":"2025-01-01","assets":2}]})
class RefreshGuardTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime, timezone
        self.now = datetime(2026,11,26,tzinfo=timezone.utc)
        self.row = {"history_data":[{"date":"2026-11-14","assets":100},{"date":"2026-11-21","assets":90}],
                    "ledger_data":[],
                    "performance_attribution":{"version":"v1.0","engine_version":ENGINE_VERSION,"nav_as_of":"2026-11-21","ledger_count":0,"history_count":2,
                        "generated_at":"2026-11-25T00:00:00+00:00","pnl":{"1W":{}},"factor":{"status":"OK"}}}
    def reason(self):
        from build_performance_attribution import refresh_reason
        return refresh_reason(self.row,self.now)
    def test_fresh_skips(self):
        self.assertIsNone(self.reason())
    def test_invalidated_rebuilds(self):
        self.row["performance_attribution"]=None
        self.assertEqual(self.reason(),"missing_or_invalidated")
    def test_changed_nav_rebuilds(self):
        self.row["history_data"].append({"date":"2026-11-24","assets":95})
        self.assertEqual(self.reason(),"source_mismatch")
    def test_weekly_refresh(self):
        self.row["performance_attribution"]["generated_at"]="2026-11-19T00:00:00+00:00"
        self.assertEqual(self.reason(),"weekly_source_refresh")
    def test_factor_error_retry(self):
        self.row["performance_attribution"]["factor"]["status"]="UNAVAILABLE"
        self.assertEqual(self.reason(),"retry_factor_source")
    def test_invalid_timestamp(self):
        self.row["performance_attribution"]["generated_at"]="bad"
        self.assertEqual(self.reason(),"invalid_report_metadata")

class QualityTests(unittest.TestCase):
    def test_split_inference(self):
        from performance_data_quality import split_basis
        from build_performance_attribution import close
        a,b,c=pd.to_datetime(["2025-01-02","2025-02-03","2025-03-03"])
        price=pd.Series([25.,26.],index=[a,c])
        tx=[{"date":a,"qty":10.,"flow":-1000.},{"date":c,"qty":-40.,"flow":1040.}]
        chosen,basis=split_basis(tx,{b:4.},price,None,False,close)
        self.assertEqual(basis,"inferred_as_traded_converted")
        self.assertEqual(chosen[0]["qty"],40.)
        self.assertEqual(tx[0]["qty"],10.)
        normalized=[{"date":a,"qty":40.,"flow":-1000.},tx[1]]
        self.assertEqual(split_basis(normalized,{b:4.},price,None,False,close)[1],"inferred_already_split_normalized")
    def test_quarantine_and_cash(self):
        from performance_data_quality import reconcile_transactions,cash_reconciliation
        from build_performance_attribution import close
        a,b,c=pd.to_datetime(["2025-01-02","2025-02-03","2025-03-03"])
        tx=[{"date":a,"ticker":"X","qty":2.,"flow":-20.,"type":"buy"},{"date":b,"ticker":"X","qty":-3.,"flow":30.,"type":"sell"}]
        m={"assets":{},"fx":None}
        adjusted,diag,excluded=reconcile_transactions(tx,{"X":"TW"},m,close)
        self.assertEqual(diag[0]["raw_inventory"]["ending_shares"],-1.)
        m["quarantined"]=excluded
        nav={b:100.,c:95.}
        p=window_pnl(nav,adjusted,{"X":"TW"},m,b,c)
        self.assertEqual(p["historical_issues_no_window_trades"],["X"])
        self.assertEqual(p["unexplained_twd"],-5.)
        r=cash_reconciliation(nav,tx,{"1M":p})["1M"]
        self.assertFalse(r["opening_cash_balance_verified"])
        self.assertAlmostEqual(r["bridge_error_twd"],0.)
class CoverageTests(unittest.TestCase):
    def test_fund_nav_parser(self):
        from performance_market_data import parse_fund_nav
        html="<h1>安聯台灣科技基金</h1><table><tr><td>2026/11/20</td><td>497.65</td></tr><tr><td>2026/11/19</td><td>542.60</td></tr></table>"
        s=parse_fund_nav(html,"安聯台灣科技基金")
        self.assertEqual(s.loc[pd.Timestamp("2026-11-20")],497.65)
        with self.assertRaises(ValueError):parse_fund_nav(html,"統一黑馬基金")
    def test_closed_fund_endpoint_only(self):
        a,b,c,d=pd.to_datetime(["2025-01-01","2025-01-02","2025-02-02","2025-03-01"])
        tx=[{"date":b,"ticker":"F","qty":2.,"flow":-200.,"type":"buy"},{"date":c,"ticker":"F","qty":-2.,"flow":250.,"type":"sell"}]
        m={"assets":{"F":{"price":pd.Series(dtype=float),"splits":[],"foreign":False,"bucket":"taiwan_equity","source":"test"}},"fx":None}
        p=window_pnl({a:1000.,d:1050.},tx,{"F":"基金"},m,a,d)
        self.assertAlmostEqual(p["asset_pnl_twd"],50.)
        self.assertEqual(p["unallocated_pnl_twd"],50.)
        self.assertIsNone(p["rows"][0]["price_twd"])
    def test_irregular_factor_interval(self):
        from build_performance_attribution import factor_periods
        a,b=pd.to_datetime(["2025-01-03","2025-01-13"])
        dates=pd.bdate_range(a,b)
        ff=pd.DataFrame(0.001,index=dates,columns=FACTORS[:6]+["RF"])
        px=pd.Series(100.,index=pd.date_range(a,b))
        p,skip=factor_periods({a:100.,b:101.},[],px,ff,px,px)
        self.assertEqual(len(p),1);self.assertAlmostEqual(p.iloc[0]["duration_weeks"],10/7)
        self.assertFalse(skip)
class RollingTests(unittest.TestCase):
    def test_prior_only_and_link(self):
        from performance_rolling_factor import rolling_report
        from build_performance_attribution import windows_for
        n=90; rng=np.random.default_rng(99)
        ends=pd.date_range("2024-01-13",periods=n,freq="7D")
        f=rng.normal(0,.02,(n,8));ru=.001+f@np.arange(1,9)/10+rng.normal(0,.001,n)
        fx=rng.normal(0,.005,n);rt=(1+ru)*(1+fx)-1
        p=pd.DataFrame(f,columns=FACTORS)
        p["start"]=ends-pd.Timedelta(days=7);p["end"]=ends;p["usd"]=ru;p["twd"]=rt;p["fx"]=fx;p["RF"]=.0005
        nav={d:100. for d in [p.iloc[0]["start"]]+list(ends)}
        r=rolling_report(p,nav,FACTORS,carino,windows_for)
        self.assertEqual(r["status"],"OK");self.assertFalse(r["point_in_time_vintages_verified"])
        self.assertGreater(r["evaluated_intervals"],0)
        for row in r["rows"]:
            self.assertGreaterEqual((pd.Timestamp(row["start"])-pd.Timestamp(row["train_end"])).days,60)
            self.assertAlmostEqual(sum(row["contributions_pp"].values()),row["actual_return_pct"])
        latest=r["latest"]
        changed=p.copy();changed.loc[changed["end"]==pd.Timestamp(latest["end"]),"usd"]+=.1
        r2=rolling_report(changed,nav,FACTORS,carino,windows_for)
        self.assertEqual(latest["beta"],r2["latest"]["beta"])
        for w in r["windows"].values():
            self.assertAlmostEqual(sum(w["contributions_pp"].values()),w["total_return_pct"])
        self.assertEqual(rolling_report(p.iloc[:52],nav,FACTORS,carino,windows_for)["status"],"INSUFFICIENT_SAMPLE")
class ArchiveTests(unittest.TestCase):
    def test_archive_merges_valid_identity(self):
        import tempfile
        from performance_market_data import merge_fund_archive
        from pathlib import Path
        recent=pd.Series([100.],index=pd.to_datetime(["2026-11-20"]))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"nav.csv"
            p.write_text("ticker,fund_id,currency,date,nav,source\n安聯台灣科技,ACDD04-NTDEQ0004,TWD,2025-01-02,50,official\n",encoding="utf-8")
            self.assertEqual(len(merge_fund_archive("安聯台灣科技",recent,p)),2)
            p.write_text("ticker,fund_id,currency,date,nav,source\n安聯台灣科技,WRONG,TWD,2025-01-02,50,official\n",encoding="utf-8")
            with self.assertRaises(ValueError):merge_fund_archive("安聯台灣科技",recent,p)
class PITTests(unittest.TestCase):
    def test_captured_pair(self):
        from performance_pit_nav import build_pit
        a,b=pd.to_datetime(["2026-11-14","2026-11-21"])
        tx=[{"date":a,"type":"deposit","ticker":"","qty":0.,"flow":1000.},
            {"date":a,"type":"buy","ticker":"X","qty":2.,"flow":-200.,"category":"台股"}]
        def rec(d,p):
            nav=800+2*p
            return {"date":str(d.date()),"assets":nav,"valuation":{"version":"v1","date":str(d.date()),"captured_at":str(d.date())+"T10:00:00+08:00","ledger_count":2,"cash_twd":800,"nav_cash_twd":800,"fx_usdtwd":32,"invested_twd":2*p,"nav_unrounded_twd":nav,"holdings":[{"ticker":"X","category":"台股","currency":"TWD","shares":2,"native_price":p,"fx_to_twd":1,"market_value_twd":2*p,"price_source":"price_map"}]}}
        r=[rec(a,100),rec(b,105)]
        w={"1W":{"start":str(a.date()),"end":str(b.date())}}
        out,_=build_pit(r,tx,{a:1000,b:1010},w)
        self.assertEqual(out["pair_count"],1)
        self.assertEqual(out["windows"]["1W"]["asset_pnl_twd"],10)
        r[0].pop("valuation")
        out,_=build_pit(r,tx,{a:1000,b:1010},w)
        self.assertEqual(out["pair_count"],0)
class BrinsonTests(unittest.TestCase):
    def test_effects_identity(self):
        from performance_brinson import effects
        wp=np.array([.6,.4,0.]);wb=np.array([.4,.4,.2])
        rp=np.array([.1,.02,.03]);rb=np.array([.08,.04,.03])
        p,b,a,s,i=effects(wp,rp,wb,rb)
        self.assertAlmostEqual((a+s+i).sum(),p-b)
        self.assertAlmostEqual(s[2]+i[2],0.)
    def test_no_legacy_attribution(self):
        from performance_brinson import build_brinson
        self.assertEqual(build_brinson({},[],{})["status"],"NO_ELIGIBLE_CAPTURED_INTERVAL")
class ActualAuditTests(unittest.TestCase):
    def test_actual_window_and_residual_not_certified(self):
        from performance_actual_audit import window_check
        a,b=pd.to_datetime(["2026-01-01","2026-01-08"])
        nav={a:1000.,b:1150.}
        tx=[{"date":b,"type":"deposit","flow":100.}]
        w={"start":"2026-01-01","end":"2026-01-08","external_flow_twd":100.,
           "actual_pnl_twd":50.,"asset_pnl_twd":30.,"explicit_other_cashflow_twd":0.,
           "unexplained_twd":20.,"dietz_return_pct":5.,"rows":[{"pnl_twd":30.}]}
        cash={"identity_error_twd":0.,"explicit_other_cashflow_twd":0.,"unexplained_twd":20.}
        fx={"identity_error_twd":0.}
        r=window_check(nav,tx,w,cash,fx)
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        self.assertEqual(r["checks"]["pnl_identity"]["status"],"PASS")
        self.assertIn("MATERIAL_UNEXPLAINED_PNL",r["reasons"])
        self.assertAlmostEqual(r["abs_residual_pct_opening_nav"],2.)
        w["dietz_return_pct"]=6.
        self.assertEqual(window_check(nav,tx,w,cash,fx)["status"],"FAIL")

    def test_policy_scope_is_not_missing_history(self):
        from performance_actual_audit import audit_benchmark
        dates=pd.to_datetime(["2026-01-01","2026-01-08","2026-01-15"])
        nav=dict.fromkeys(dates,100.)
        row={"start":"2026-01-08","end":"2026-01-15","portfolio_return_pct":2.,
             "benchmark_return_pct":1.,"active_return_pp":1.,"effects_pp":{"allocation":1.}}
        report={"benchmark":{"approved":True,"effective_date":"2026-01-08"},"periods":[row]}
        result=audit_benchmark(nav,report,{})
        self.assertEqual(result["status"],"ARITHMETIC_PASS")
        self.assertEqual(result["excluded_by_policy_scope"],1)
        self.assertEqual(result["in_scope_intervals"],1)
        report["periods"]=[row,row]
        self.assertEqual(audit_benchmark(nav,report,{})["status"],"FAIL")

    def test_audit_does_not_certify_provenance(self):
        from performance_actual_audit import build_audit
        dates=pd.to_datetime(["2026-01-01","2026-01-08"])
        r=build_audit(dict.fromkeys(dates,100.),[],{}, {},{"snapshots":[]},{},{},{},{},{},{},{})
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        self.assertFalse(r["execution_permission"])
        self.assertFalse(r["formal_attribution_permission"])
        self.assertIn("INDEPENDENT_PROVENANCE_UNVERIFIED",[x["code"] for x in r["findings"]])

    def test_missing_pnl_checks_and_factor_checks_remain_open(self):
        from performance_actual_audit import window_check, audit_factor
        a, b = pd.to_datetime(["2026-01-03", "2026-01-10"])
        nav = {a: 1000., b: 1000.}
        pnl = {"start": str(a.date()), "end": str(b.date()), "external_flow_twd": 0.,
               "actual_pnl_twd": 0., "asset_pnl_twd": 0., "explicit_other_cashflow_twd": 0.,
               "unexplained_twd": 0., "dietz_return_pct": 0., "rows": []}
        window = window_check(nav, [], pnl, {}, {})
        self.assertIn("PNL_CHECK_UNAVAILABLE", window["reasons"])
        factor = audit_factor(nav, {"status": "OK", "coverage": {"lag_days": 0, "available_intervals": 1},
                                    "windows": {"1W": {"contributions_pp": {"RF": 0.}}}})
        self.assertEqual(factor["status"], "REVIEW_REQUIRED")
        self.assertIn("FACTOR_CHECK_UNAVAILABLE", factor["reasons"])

    def test_remediation_needs_positive_evidence_for_the_same_scope(self):
        from performance_actual_audit import build_audit
        from performance_audit_remediation import build_remediation
        a, b, c = pd.to_datetime(["2026-01-03", "2026-01-10", "2026-01-17"])
        nav = dict.fromkeys((a, b, c), 1000.)
        start, middle, end = [str(d.date()) for d in (a, b, c)]
        raw_row = {"start": start, "end": middle, "portfolio_return_pct": 0.,
                   "benchmark_return_pct": 0., "active_return_pp": 0.,
                   "effects_pp": {"nav_bridge": 0.}, "start_nav_gap_twd": 100.,
                   "end_nav_gap_twd": 0.}
        price = {"periods": [raw_row],
                 "skipped": [{"start": middle, "end": end, "reason": "missing quote"}]}
        adjusted = {"status": "WAITING_POLICY_EFFECTIVE_HISTORY",
                    "benchmark": {"approved": True, "effective_date": "2026-01-24"}}
        pit = {"snapshots": [{"date": middle, "status": "INVALID", "reason": "bad fingerprint"}]}
        gate = {"basis": "price_comparison_only", "review_intervals": 1}
        audit = build_audit(nav, [], {}, {}, pit, price, adjusted, gate, {}, {},
                            {"status": "INSUFFICIENT_SAMPLE"}, {})
        benchmark = audit["modules"]["adjusted_benchmark"]
        self.assertEqual(benchmark["reasons"], ["WAITING_POLICY_EFFECTIVE_HISTORY"])
        audit["windows"]["SI"] = {"start": start, "end": end, "status": "ARITHMETIC_PASS"}
        reconciliation = {
            "capture_continuity": {"status": "WAITING_ADJACENT_CAPTURE"},
            "residual_localization": {
                "status": "REVIEW_REQUIRED",
                "windows": {"SI": {"status": "RECONCILED"}},
                "periods": [{"start": start, "end": middle, "status": "REVIEW_REQUIRED", "residual_twd": 20.},
                            {"start": middle, "end": end, "status": "REVIEW_REQUIRED", "residual_twd": -20.}],
            },
        }
        result = build_remediation(nav, audit, reconciliation, pit, price, adjusted, {}, gate)
        by_route = {(r["scope"], r["route"]): r for r in result["cases"]}
        self.assertIn(("INDEPENDENT_PROVENANCE", "SOURCE"), by_route)
        self.assertEqual(by_route[("CAPTURE", "SOURCE")]["end"], middle)
        self.assertIn(("CAPTURE_PAIR", "SAMPLE"), by_route)
        self.assertIn(("FACTOR", "SAMPLE"), by_route)
        self.assertIn(("ADJUSTED_BENCHMARK", "SAMPLE"), by_route)
        self.assertNotIn(("ADJUSTED_BENCHMARK", "SOURCE"), by_route)
        self.assertEqual(by_route[("PRICE_BENCHMARK", "SOURCE")]["evidence"]["in_scope_gaps"][0]["reason"], "missing quote")
        self.assertEqual(by_route[("PNL", "SOURCE")]["evidence"]["affected_interval_count"], 2)
        self.assertFalse(result["verified_checks"])
        self.assertFalse(result["formal_attribution_permission"])
        self.assertFalse(result["execution_permission"])
        reconciliation["residual_localization"]["periods"] = []
        clean = build_remediation(nav, audit, reconciliation, pit, price, adjusted, {}, gate)
        self.assertEqual([(x["scope"], x["start"], x["end"]) for x in clean["verified_checks"]],
                         [("PNL", start, end)])


class ActualReconciliationTests(unittest.TestCase):
    def test_residual_localization_telescopes(self):
        from performance_actual_reconciliation import residual_report
        from build_performance_attribution import close
        a,b,c=pd.to_datetime(["2025-11-22","2025-12-27","2026-11-28"])
        nav={a:1000.,b:950.,c:1000.}
        tx=[{"date":a,"ticker":"","qty":0.,"type":"deposit","flow":1000.}]
        market={"assets":{},"fx":None}
        pnl={"12M":window_pnl(nav,tx,{},market,a,c),"YTD":window_pnl(nav,tx,{},market,b,c)}
        r=residual_report(nav,tx,{},market,pnl,window_pnl,close,{})
        self.assertEqual(r["complete_intervals"],2)
        self.assertAlmostEqual(r["periods"][0]["residual_twd"],-50.)
        self.assertAlmostEqual(r["periods"][1]["segment_cumulative_residual_twd"],0.)
        self.assertAlmostEqual(r["windows"]["12M"]["difference_twd"],0.)
        self.assertAlmostEqual(r["twelve_month_vs_ytd"]["direct_subperiod_residual_twd"],-50.)
        self.assertAlmostEqual(r["twelve_month_vs_ytd"]["nonadditivity_twd"],0.)

    def test_missing_endpoint_never_certified(self):
        from performance_actual_reconciliation import endpoint,residual_report
        from build_performance_attribution import close
        a,b=pd.to_datetime(["2026-01-03","2026-01-10"])
        nav={a:1000.,b:1100.}
        tx=[{"date":a,"ticker":"X","qty":1.,"type":"buy","flow":-100.}]
        market={"assets":{},"fx":None}
        self.assertIsNone(endpoint(nav,tx,{"X":"台股"},market,a,close)["complete_endpoint_gap_twd"])
        pnl={"SI":window_pnl(nav,tx,{"X":"台股"},market,a,b)}
        r=residual_report(nav,tx,{"X":"台股"},market,pnl,window_pnl,close,{})
        self.assertEqual(r["complete_intervals"],0)
        self.assertIsNone(r["windows"]["SI"]["adjacent_residual_twd"])
        self.assertEqual(r["segments"],[])

    def test_linked_dietz_and_flow_timing(self):
        from performance_actual_reconciliation import return_report,dietz
        a,b,c=pd.to_datetime(["2025-01-01","2025-01-08","2025-01-15"])
        nav={a:100.,b:210.,c:231.}
        tx=[{"date":b,"type":"deposit","flow":100.}]
        pnl={"SI":{"start":"2025-01-01","end":"2025-01-15","dietz_return_pct":31/150*100},
             "1W":{"start":"2025-01-08","end":"2025-01-15","dietz_return_pct":10.}}
        r=return_report(nav,tx,pnl)["windows"]
        self.assertAlmostEqual(r["SI"]["linked_dietz_pct"],21.)
        self.assertAlmostEqual(r["SI"]["single_dietz_pct"],31/150*100)
        self.assertIsNone(r["SI"]["flow_free_twr"]["return_pct"])
        self.assertEqual(r["SI"]["flow_free_twr"]["status"],"FLOW_TIMING_UNVERIFIED")
        self.assertAlmostEqual(r["1W"]["flow_free_twr"]["return_pct"],10.)
        self.assertAlmostEqual(r["SI"]["legacy_dietz_difference_pp"],0.)

    def test_invalid_interval_does_not_bridge(self):
        from performance_actual_reconciliation import return_report
        a,b,c=pd.to_datetime(["2026-01-01","2026-01-08","2026-01-15"])
        nav={a:100.,b:100.,c:110.}
        tx=[{"date":a+pd.Timedelta(days=1),"type":"withdraw","flow":-200.}]
        w={"SI":{"start":"2026-01-01","end":"2026-01-15"}}
        r=return_report(nav,tx,w)["windows"]["SI"]
        self.assertEqual(r["status"],"INCOMPLETE_DIETZ")
        self.assertIsNone(r["linked_dietz_pct"])

    def test_xirr_act365_and_multiple_signs(self):
        from performance_actual_reconciliation import xirr
        a,b,c=pd.to_datetime(["2023-01-01","2024-01-01","2024-12-31"])
        r=xirr({a:100.,b:110.},[],a,b)
        self.assertEqual(r["status"],"UNIQUE_ROOT_ON_RECORDED_CASHFLOWS")
        self.assertAlmostEqual(r["annualized_pct"],10.)
        self.assertAlmostEqual(r["xnpv_residual_twd"],0.)
        # -100, +230, -132 has two roots (10%, 20%).
        tx=[{"date":b,"type":"withdraw","flow":-230.},{"date":c,"type":"deposit","flow":232.}]
        r=xirr({a:100.,c:100.},tx,a,c)
        self.assertEqual(r["status"],"AMBIGUOUS_SIGN_PATTERN")
        self.assertIsNone(r["annualized_pct"])
        self.assertEqual(len(r["candidate_annualized_pct"]),2)
        self.assertAlmostEqual(r["candidate_annualized_pct"][0],10.,places=6)
        self.assertAlmostEqual(r["candidate_annualized_pct"][1],20.,places=6)

    def test_capture_continuity_breaks_on_missing_week(self):
        from performance_actual_reconciliation import capture_continuity
        dates=pd.to_datetime(["2026-11-07","2026-11-14","2026-11-28"])
        rows=[{"date":str(d.date()),"status":"CAPTURED","capture_mode":"automated_completed_daily_marks",
               "quote_dates_verified":True,"fallback_count":0} for d in dates]
        pairs=[{"start":"2026-11-07","end":"2026-11-14","status":"OK"},
               {"start":"2026-11-14","end":"2026-11-28","status":"OK"}]
        r=capture_continuity(dict.fromkeys(dates,100.),{"snapshots":rows,"adjacent_pairs":pairs})
        self.assertEqual(r["missing_or_invalid_scheduled_count"],1)
        self.assertEqual(len(r["segments"]),2)
        self.assertEqual(r["latest_segment"]["pairs"],0)
        self.assertEqual(r["segments"][0]["pairs"],1)


class PrivatePublishDiagnosticsTests(unittest.TestCase):
    def test_stage_does_not_expose_error_message(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from build_performance_attribution import publish_stage
        buf=StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(ValueError):
                with publish_stage("VALIDATE_ECONOMETRICS"):
                    raise ValueError("PRIVATE_LEDGER_SECRET")
        self.assertIn("stage=VALIDATE_ECONOMETRICS",buf.getvalue())
        self.assertIn("type=ValueError",buf.getvalue())
        self.assertNotIn("PRIVATE_LEDGER_SECRET",buf.getvalue())
    def test_cancellation_label_is_allowlisted(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from build_performance_attribution import safe_failure
        class APIError(Exception):
            code="57014"
            message="canceling statement due to statement timeout"
        buf=StringIO()
        with redirect_stdout(buf):
            safe_failure("PUBLISH_RPC",APIError())
            err=APIError()
            err.message="PRIVATE_PAYLOAD"
            safe_failure("PUBLISH_RPC",err)
        self.assertIn("cancellation=STATEMENT_TIMEOUT",buf.getvalue())
        self.assertIn("cancellation=QUERY_CANCELED",buf.getvalue())
        self.assertNotIn("PRIVATE_PAYLOAD",buf.getvalue())
    def test_readback_strict(self):
        from build_performance_attribution import verify_report_readback
        verify_report_readback({"a":[1,2]},'{"a":[1,2]}')
        self.assertNotEqual(1.2345678901234567e20,123456789012345670000)
        verify_report_readback({"a":1.2345678901234567e20,"b":1e-7,"c":True},
                               '{"c":true,"b":0.0000001,"a":123456789012345670000}')
        verify_report_readback({"a":-0.0},'{"a":0.000}')
        for expected,actual in (
            ({"a":[1,2]},'{"a":[1,3]}'),
            ({"a":1.2345678901234567e20},'{"a":123456789012345670001}'),
            ({"a":0.1},'{"a":0.100000000000000001}'),
            ({"a":True},'{"a":1}'),
            ({"a":1},'{"a":"1"}'),
            ({"a":[1,2]},'{"a":[2,1]}'),
            ({"a":[1,2]},'{"a":[1]}'),
            ({"a":None},'{}'),
            ({"a":1},'{"a":1,"a":1}'),
            ({"a":1},'{"a":NaN}'),
            ({"a":1},None),
            ({"a":1},{"a":1}),
            ({"generated_at":"old"},'{"generated_at":"new"}'),
        ):
            with self.subTest(actual=actual):
                with self.assertRaises(RuntimeError):
                    verify_report_readback(expected,actual)

    def test_readback_diagnostics_do_not_log_private_keys(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from build_performance_attribution import verify_report_readback
        buf=StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(RuntimeError):
                verify_report_readback({"financial_econometrics":{"PRIVATE_ASSET":12345}},
                                       '{"financial_econometrics":{"PRIVATE_ASSET":54321}}')
        self.assertIn("section=financial_econometrics kind=NUMBER",buf.getvalue())
        self.assertNotIn("PRIVATE_ASSET",buf.getvalue())
        self.assertNotIn("12345",buf.getvalue())
        self.assertNotIn("54321",buf.getvalue())

class SplitReportStorageTests(unittest.TestCase):
    def test_lossless_split(self):
        from build_performance_attribution import split_private_report
        import copy
        detail={"version":"1.3","status":"RESEARCH_ONLY","research_only":True,
                "execution_permission":False,"panel":{"rows":[[1,2],[3,4]]}}
        full={"version":"v1.0","financial_econometrics":detail,"pnl":{"x":3}}
        original=copy.deepcopy(full)
        summary,stored=split_private_report(full,"11111111-1111-4111-8111-111111111111")
        self.assertEqual(full,original)
        self.assertEqual(stored,detail)
        self.assertNotIn("panel",summary["financial_econometrics"])
        self.assertEqual(summary["financial_econometrics"]["storage"],"SPLIT_V1")
        self.assertEqual({**summary,"financial_econometrics":stored},full)
        with self.assertRaises(ValueError):
            split_private_report({**full,"financial_econometrics":{**detail,"execution_permission":True}},
                                 "11111111-1111-4111-8111-111111111111")

class ChunkedReportStorageTests(unittest.TestCase):
    def test_utf8_exact_chunks_and_digest(self):
        import hashlib
        from unittest.mock import patch
        from build_performance_attribution import prepare_chunked_report
        detail={"version":"1.5.3","status":"RESEARCH_ONLY","research_only":True,
                "execution_permission":False,"text":"金融計量😀"*30,"v":1.2345678901234567e20}
        full={"financial_econometrics":detail,"pnl":{"x":1}}
        with patch("build_performance_attribution.CHUNK_BYTES",17):
            summary,stored,parts=prepare_chunked_report(full,"11111111-1111-4111-8111-111111111111")
        raw="".join(parts)
        self.assertEqual(json.loads(raw),stored)
        self.assertEqual(stored,detail)
        self.assertTrue(all(0<len(x.encode("utf-8"))<=17 for x in parts))
        manifest=summary["financial_econometrics"]
        self.assertEqual(manifest["detail_sha256"],hashlib.sha256(raw.encode("utf-8")).hexdigest())
        self.assertEqual(manifest["detail_bytes"],len(raw.encode("utf-8")))
        self.assertEqual(manifest["part_count"],len(parts))
        self.assertEqual(manifest["detail_format"],"CHUNKED_JSON_V1")
        self.assertEqual(full["financial_econometrics"],detail)

    def test_stage_retry_and_exact_readback(self):
        from unittest.mock import MagicMock,patch
        from types import SimpleNamespace
        from build_performance_attribution import stage_detail_chunks,readback_chunks
        client=MagicMock();detail={"x":"中文","y":0.1}
        parts=['{"x":"中文",','"y":0.1}']
        client.rpc.return_value.execute.side_effect=[RuntimeError("ambiguous"),SimpleNamespace(data=True),SimpleNamespace(data=True)]
        with patch("build_performance_attribution.time.sleep"):
            stage_detail_chunks(client,1,"id",parts)
        self.assertEqual(client.rpc.call_args_list[0],client.rpc.call_args_list[1])
        client.rpc.return_value.execute.side_effect=[SimpleNamespace(data=x) for x in parts]
        readback_chunks(client,1,"id",parts,detail)
        client.rpc.return_value.execute.side_effect=[SimpleNamespace(data=parts[0]),SimpleNamespace(data='"y":0.2}')]
        with self.assertRaises(RuntimeError):readback_chunks(client,1,"id",parts,detail)

    def test_finalize_ambiguous_only_recovers_exact_parent(self):
        from unittest.mock import MagicMock,patch
        from build_performance_attribution import finalize_chunked_report
        client=MagicMock();client.rpc.return_value.execute.side_effect=RuntimeError("gateway")
        summary={"generated_at":"new","financial_econometrics":{"report_id":"id"}}
        row={"ledger_data":[],"history_data":[],"performance_attribution":{"generated_at":"old"}}
        with patch("build_performance_attribution.fetch_parent_text",return_value=json.dumps(summary)):
            finalize_chunked_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,1)
        self.assertEqual(client.rpc.call_args.args[1]["p_previous_generated_at"],"old")
        with patch("build_performance_attribution.fetch_parent_text",return_value='{"generated_at":"different"}'):
            with self.assertRaises(RuntimeError):finalize_chunked_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,2)

class SealedPublishTests(unittest.TestCase):
    def test_retry_only_same_cas_and_exact_recovery(self):
        from unittest.mock import MagicMock,patch
        from types import SimpleNamespace
        from build_performance_attribution import finalize_sealed_report
        class APIError(Exception):
            code="520"
        row={"ledger_data":[],"history_data":[],"performance_attribution":{"generated_at":"old","financial_econometrics":{"report_id":"old-id"}}}
        summary={"generated_at":"new","financial_econometrics":{"report_id":"new-id"}}
        client=MagicMock()
        client.rpc.return_value.execute.side_effect=[APIError(),SimpleNamespace(data=True)]
        with patch("build_performance_attribution.fetch_parent_text",return_value=json.dumps(row["performance_attribution"])),patch("build_performance_attribution.time.sleep"):
            finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,2)
        self.assertEqual(client.rpc.call_args_list[0],client.rpc.call_args_list[1])
        self.assertEqual(client.rpc.call_args.args[0],"finalize_econometrics_report_v135")
        self.assertEqual(client.rpc.call_args.args[1]["p_previous_generated_at"],"old")
        client.reset_mock()
        client.rpc.return_value.execute.side_effect=APIError()
        with patch("build_performance_attribution.fetch_parent_text",return_value=json.dumps(summary)):
            finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,1)
        client.reset_mock()
        with patch("build_performance_attribution.fetch_parent_text",return_value='{"generated_at":"intervening"}'):
            with self.assertRaises(APIError):finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,1)
        client.reset_mock()
        with patch("build_performance_attribution.fetch_parent_text",return_value=json.dumps(row["performance_attribution"])),patch("build_performance_attribution.time.sleep"):
            with self.assertRaises(APIError):finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,2)

    def test_nontransient_or_cas_false_does_not_retry(self):
        from unittest.mock import MagicMock,patch
        from types import SimpleNamespace
        from build_performance_attribution import finalize_sealed_report
        class APIError(Exception):
            code="22023"
        row={"ledger_data":[],"history_data":[],"performance_attribution":{"generated_at":"old"}}
        summary={"generated_at":"new","financial_econometrics":{"report_id":"new-id"}}
        client=MagicMock()
        client.rpc.return_value.execute.side_effect=APIError()
        with patch("build_performance_attribution.fetch_parent_text",return_value='{"generated_at":"old"}'):
            with self.assertRaises(APIError):finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,1)
        client.reset_mock()
        client.rpc.return_value.execute.side_effect=None
        client.rpc.return_value.execute.return_value=SimpleNamespace(data=False)
        with self.assertRaises(RuntimeError):finalize_sealed_report(client,"portfolio_db",1,row,summary)
        self.assertEqual(client.rpc.call_count,1)

    def test_seal_idempotent_retry(self):
        from unittest.mock import MagicMock,patch
        from types import SimpleNamespace
        from build_performance_attribution import seal_chunked_report
        class APIError(Exception):
            code="520"
        client=MagicMock()
        client.rpc.return_value.execute.side_effect=[APIError(),SimpleNamespace(data=True)]
        with patch("build_performance_attribution.time.sleep"):
            seal_chunked_report(client,1,{"financial_econometrics":{"report_id":"id"}})
        self.assertEqual(client.rpc.call_count,2)
        self.assertEqual(client.rpc.call_args_list[0],client.rpc.call_args_list[1])
        self.assertEqual(client.rpc.call_args.args[0],"seal_econometrics_report_v135")



class ConcurrentPublicationTests(unittest.TestCase):
    def test_cas_diagnostic_and_rebuild_policy(self):
        from unittest.mock import MagicMock
        from types import SimpleNamespace
        from build_performance_attribution import cas_conflict
        client=MagicMock()
        old={"ledger_data":[{"qty":1}],"history_data":[],"attribution_benchmark_policy":None,
             "performance_attribution":{"generated_at":"old","report_id":"old-id"}}
        fetch=client.table.return_value.select.return_value.eq.return_value.single.return_value.execute
        fetch.return_value=SimpleNamespace(data={**old,"ledger_data":[{"qty":2}],"performance_attribution":None})
        result=cas_conflict(client,"portfolio_db",1,old)
        self.assertEqual(result.fields,("ledger_data","performance_attribution"))
        self.assertTrue(result.rebuild)
        fetch.return_value=SimpleNamespace(data={**old,"ledger_data":[{"qty":2}],"performance_attribution":{"generated_at":"new","report_id":"new-id"}})
        self.assertFalse(cas_conflict(client,"portfolio_db",1,old).rebuild)
        fetch.return_value=SimpleNamespace(data=old)
        self.assertFalse(cas_conflict(client,"portfolio_db",1,old).rebuild)
        fetch.side_effect=RuntimeError("sensitive payload")
        self.assertFalse(cas_conflict(client,"portfolio_db",1,old).rebuild)

    def test_cas_rebuild_once_fresh_session(self):
        from contextlib import contextmanager
        from unittest.mock import Mock,patch
        from build_performance_attribution import PublishCASConflict,run_with_cas_rebuild
        sessions=[]
        @contextmanager
        def session():
            sessions.append("begin")
            try: yield
            finally: sessions.append("end")
        run=Mock(side_effect=[PublishCASConflict(("history_data",),True),"done"])
        with patch("build_performance_attribution.time.sleep"):
            self.assertEqual(run_with_cas_rebuild(run,session,"BASE"),"done")
        self.assertEqual(run.call_count,2)
        self.assertEqual(sessions,["begin","end","begin","end"])
        for mode,rebuild in [("BASE",False),("MC_OPT",True)]:
            run=Mock(side_effect=PublishCASConflict(("ledger_data",),rebuild))
            with self.assertRaises(PublishCASConflict):
                run_with_cas_rebuild(run,session,mode)
            self.assertEqual(run.call_count,1)
        run=Mock(side_effect=PublishCASConflict(("ledger_data",),True))
        with patch("build_performance_attribution.time.sleep"):
            with self.assertRaises(PublishCASConflict):
                run_with_cas_rebuild(run,session,"BASE")
        self.assertEqual(run.call_count,2)

    def test_seal_bounded_recovery_never_changes_manifest(self):
        from unittest.mock import MagicMock,patch
        from types import SimpleNamespace
        from build_performance_attribution import seal_chunked_report
        class APIError(Exception):
            code="520"
        client=MagicMock()
        client.rpc.return_value.execute.side_effect=[APIError(),APIError(),SimpleNamespace(data=True)]
        with patch("build_performance_attribution.time.sleep"):
            seal_chunked_report(client,1,{"financial_econometrics":{"report_id":"id"}})
        self.assertEqual(client.rpc.call_count,3)
        self.assertTrue(all(c==client.rpc.call_args_list[0] for c in client.rpc.call_args_list))
        client.reset_mock()
        client.rpc.return_value.execute.side_effect=APIError()
        with patch("build_performance_attribution.time.sleep"):
            with self.assertRaises(APIError):
                seal_chunked_report(client,1,{"financial_econometrics":{"report_id":"id"}})
        self.assertEqual(client.rpc.call_count,3)



class ReadbackRecoveryV137Tests(unittest.TestCase):
    class APIError(Exception):
        def __init__(self,code,message="PRIVATE_RESPONSE_BODY"):
            super().__init__(message)
            self.code=code
            self.message=message

    def fixture(self,size=300):
        from build_performance_attribution import prepare_chunked_report
        from unittest.mock import MagicMock
        rid="11111111-1111-4111-8111-111111111111"
        detail={"version":"test","status":"RESEARCH_ONLY","research_only":True,
                "execution_permission":False,"text":"x"*size,"n":0.1}
        parent={"report_id":rid,"execution_permission":False,"generated_at":"test",
                "financial_econometrics":detail}
        summary,detail,parts=prepare_chunked_report(parent,rid)
        client=MagicMock()
        return rid,summary,detail,parts,client

    def test_gateway_classification_and_retry_limits(self):
        from unittest.mock import Mock,patch
        from build_performance_attribution import ReadbackRetryBudget,transient_readback_error,transient_publish_error
        error=self.APIError
        self.assertTrue(transient_readback_error(error("525")))
        self.assertFalse(transient_publish_error(error("525")))
        for code in ("526","401","403","22023","PGRST116",""):
            self.assertFalse(transient_readback_error(error(code)))
        self.assertFalse(transient_readback_error(error("57014","canceling statement due to user request")))
        self.assertTrue(transient_readback_error(error("57014","canceling statement due to statement timeout")))
        with patch("build_performance_attribution.time.sleep"):
            op=Mock(side_effect=[error("525"),error("520"),"ok"])
            budget=ReadbackRetryBudget()
            self.assertEqual(budget.read(op,"CHUNK_READ_RETRY"),"ok")
            self.assertEqual(op.call_count,3)
            self.assertEqual(budget.remaining,6)
            for _ in range(6):
                op=Mock(side_effect=[error("525"),"ok"])
                self.assertEqual(budget.read(op,"CHUNK_READ_RETRY"),"ok")
            op=Mock(side_effect=error("525"))
            with self.assertRaises(self.APIError):budget.read(op,"CHUNK_READ_RETRY")
            self.assertEqual(op.call_count,1)
            op=Mock(side_effect=error("525"))
            with self.assertRaises(self.APIError):ReadbackRetryBudget().read(op,"CHUNK_READ_RETRY")
            self.assertEqual(op.call_count,3)
            op=Mock(side_effect=error("526"))
            with self.assertRaises(self.APIError):ReadbackRetryBudget().read(op,"CHUNK_READ_RETRY")
            self.assertEqual(op.call_count,1)

    def test_large_exact_readback_recovers_same_chunk(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from build_performance_attribution import verify_published_readback
        rid,summary,detail,parts,client=self.fixture(40_080_000)
        self.assertEqual(len(parts),41)
        self.assertGreater(summary["financial_econometrics"]["detail_bytes"],40_000_000)
        raw=json.dumps(summary)
        calls=[SimpleNamespace(data=x) for x in parts]
        calls.insert(17,self.APIError("525"))
        client.rpc.return_value.execute.side_effect=calls
        with patch("build_performance_attribution.fetch_parent_text",return_value=raw),patch("build_performance_attribution.time.sleep"):
            verify_published_readback(client,"portfolio_db",1,rid,summary,parts,detail)
        self.assertEqual(client.rpc.call_count,42)
        self.assertEqual(client.rpc.call_args_list[17],client.rpc.call_args_list[18])
        self.assertEqual(client.rpc.call_args_list[17].args[1]["p_part_no"],17)
        self.assertTrue(all(c.args[0]=="verify_econometrics_chunk_v133" for c in client.rpc.call_args_list))

    def test_exact_mismatch_never_retries(self):
        from types import SimpleNamespace
        from build_performance_attribution import readback_chunks
        rid,summary,detail,parts,client=self.fixture()
        client.rpc.return_value.execute.return_value=SimpleNamespace(data=parts[0]+" ")
        with self.assertRaises(RuntimeError):readback_chunks(client,1,rid,parts,detail)
        self.assertEqual(client.rpc.call_count,1)

    def test_recovery_exact_manifest_and_stable_parent(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from verify_private_report_readback_v137 import recover
        rid,summary,detail,parts,client=self.fixture()
        raw=json.dumps(summary)
        client.rpc.return_value.execute.side_effect=[self.APIError("525")]+[SimpleNamespace(data=x) for x in parts]
        with patch("build_performance_attribution.fetch_parent_text",return_value=raw),patch("build_performance_attribution.time.sleep"):
            result=recover(client,"portfolio_db",1,rid)
        self.assertEqual(result,{"chunks":len(parts),"bytes":summary["financial_econometrics"]["detail_bytes"]})
        self.assertTrue(all(c.args[0]=="verify_econometrics_chunk_v133" for c in client.rpc.call_args_list))
        self.assertEqual(client.rpc.call_args_list[0],client.rpc.call_args_list[1])
        self.assertEqual(client.method_calls[0][0],"rpc")

    def test_recovery_rejects_replaced_parent_missing_or_corrupt_bytes(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from verify_private_report_readback_v137 import recover
        rid,summary,detail,parts,client=self.fixture()
        raw=json.dumps(summary)
        with patch("build_performance_attribution.fetch_parent_text",return_value=raw):
            with self.assertRaisesRegex(ValueError,"RECOVERY_PARENT_ID_OR_PERMISSION"):
                recover(client,"portfolio_db",1,"22222222-2222-4222-8222-222222222222")
        self.assertEqual(client.rpc.call_count,0)
        for body,reason in ((None,"RECOVERY_CHUNK_MISSING"),(parts[0].replace('"n":0.1','"n":0.2'),"RECOVERY_DIGEST_MISMATCH")):
            client.reset_mock()
            client.rpc.return_value.execute.side_effect=None
            client.rpc.return_value.execute.return_value=SimpleNamespace(data=body)
            with patch("build_performance_attribution.fetch_parent_text",return_value=raw):
                with self.assertRaisesRegex(ValueError,reason):recover(client,"portfolio_db",1,rid)
            self.assertEqual(client.rpc.call_count,1)
        client.reset_mock()
        client.rpc.return_value.execute.side_effect=[SimpleNamespace(data=x) for x in parts]
        with patch("build_performance_attribution.fetch_parent_text",side_effect=[raw,json.dumps({**summary,"generated_at":"new"})]):
            with self.assertRaisesRegex(ValueError,"RECOVERY_PARENT_CHANGED"):recover(client,"portfolio_db",1,rid)
        self.assertEqual(client.rpc.call_count,len(parts))



class NavChangeTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b,self.c=pd.to_datetime(["2026-11-07","2026-11-28","2026-12-05"])
        self.nav={self.a:5000.,self.b:5000.,self.c:6200.}
        self.tx=[{"date":self.b,"ticker":"X","qty":10.,"flow":-3000.,"type":"buy"},
                 {"date":self.c,"ticker":"","qty":0.,"flow":1000.,"type":"deposit"},
                 {"date":self.c,"ticker":"","qty":0.,"flow":-20.,"type":"expense","cashflow_detail":{"kind":"fee"}}]
        self.market={"assets":{"X":{"price":pd.Series([10.,11.],index=[self.b,self.c]),"foreign":True,
                     "splits":[],"bucket":"global_equity","source":"test"}},
                     "fx":pd.Series([30.,31.],index=[self.b,self.c])}
    def run_report(self):
        from performance_nav_change import build_nav_change
        return build_nav_change(self.nav,self.tx,self.tx,{"X":"US"},self.market,{},window_pnl)
    def test_period_and_money_identity(self):
        w=self.run_report()["windows"]; r=w["1W"]
        self.assertEqual(r["start"],"2026-11-28")
        self.assertEqual(w["1M"]["status"],"UNAVAILABLE")
        self.assertEqual(w["1D"]["status"],"UNAVAILABLE")
        self.assertEqual(w["YTD"]["status"],"UNAVAILABLE")
        self.assertAlmostEqual(r["nav_change_twd"],1200.)
        self.assertAlmostEqual(r["actual_pnl_twd"],200.)
        self.assertAlmostEqual(r["components_twd"]["net_external_flow_twd"],1000.)
        self.assertAlmostEqual(r["components_twd"]["price_twd"],300.)
        self.assertAlmostEqual(r["components_twd"]["fx_twd"],100.)
        self.assertAlmostEqual(r["components_twd"]["interaction_twd"],10.)
        self.assertAlmostEqual(r["components_twd"]["unexplained_twd"],-190.)
        self.assertAlmostEqual(sum(r["components_twd"].values()),1200.)
        self.assertEqual(r["other_cashflow_twd"]["fee"],-20.)
        self.assertEqual(r["status"],"PARTIAL")
    def test_missing_marks_not_zero_pnl(self):
        self.market["assets"]={}
        r=self.run_report()["windows"]["LATEST"]
        self.assertEqual(r["status"],"PARTIAL")
        self.assertEqual(len(r["missing"]),1)
        self.assertEqual(r["security_rows"],[])
        self.assertAlmostEqual(r["components_twd"]["unexplained_twd"],220.)
    def test_calendar_target_and_actual_dates(self):
        self.nav[pd.Timestamp("2026-11-04")]=4900.
        r=self.run_report()["windows"]["1M"]
        self.assertEqual(r["target_start"],"2026-11-05")
        self.assertEqual(r["start"],"2026-11-04")
        self.assertEqual(r["start_lag_days"],1)
    def test_custom_adjacent_observed_intervals(self):
        report=self.run_report()
        self.assertEqual(report["custom_basis"],"ADJACENT_OBSERVED_MONEY_SUM")
        intervals=report["custom_intervals"]
        self.assertEqual([(r["start"],r["end"]) for r in intervals],
                         [("2026-11-07","2026-11-28"),("2026-11-28","2026-12-05")])
        self.assertTrue(all(r["status"]!="UNAVAILABLE" for r in intervals))
        self.assertAlmostEqual(sum(r["nav_change_twd"] for r in intervals),1200.)
        self.assertTrue(all(abs(sum(r["components_twd"].values())-r["nav_change_twd"])<.02 for r in intervals))

    def test_invalid_identity_rejected(self):
        from performance_nav_change import summarize
        from performance_cashflow import interval
        p=window_pnl(self.nav,self.tx,{"X":"US"},self.market,self.b,self.c)
        c=interval(self.nav,self.tx,{"X":"US"},p)
        p["rows"][0]["price_twd"]+=1.
        with self.assertRaises(ValueError):summarize(p,c)

# V111 runtime archive boundary needs the pinned financial Python dependencies.
class ControllerArchiveRuntimeBoundary(unittest.TestCase):
    def test_correlated_archive_write_denial_before_rpc(self):
        from unittest.mock import patch, Mock
        import pandas as pd
        from econometrics_vintage_archive import archive_status
        from econometrics_prospective import validate_status
        from econometrics_prospective_controller import capture_status
        from econometrics_panel import decision
        client=Mock()
        client.rpc.side_effect=AssertionError("unauthorized archive RPC")
        origin="2026-12-12"
        report={"status":"RESEARCH_ONLY","panel":{"timestamps":[origin],"observed_at":(decision(origin)+pd.Timedelta(minutes=5)).isoformat()},"cross_asset_summary":{}}
        with patch("econometrics_vintage_archive.archive_payload",side_effect=AssertionError("unexpected archive build")):
            self.assertEqual(archive_status(report,client,allow_write=False)["status"],"NOT_ATTEMPTED")
        with patch("econometrics_prospective.read_records",return_value=[]), patch("econometrics_prospective.freeze",side_effect=AssertionError("unexpected fit")):
            status=capture_status(report,client,allow_write=False)
            self.assertEqual(status["status"],"CAPTURE_NOT_AUTHORIZED")
            self.assertTrue(validate_status(status))
        client.rpc.assert_not_called()

class DateAndIntervalBoundaryTests(unittest.TestCase):
    def test_same_instant_across_timezones_maps_to_same_taipei_day(self):
        from build_performance_attribution import day
        utc_instant = day("2026-01-31T16:00:00Z")
        tpe_instant = day("2026-02-01T00:00:00+08:00")
        before_midnight = day("2026-01-31T15:59:59Z")
        self.assertEqual(utc_instant, pd.Timestamp("2026-02-01"))
        self.assertEqual(tpe_instant, pd.Timestamp("2026-02-01"))
        self.assertEqual(utc_instant, tpe_instant)
        self.assertEqual(before_midnight, pd.Timestamp("2026-01-31"))

    def test_ambiguous_naive_timestamp_and_non_date_inputs_rejected(self):
        from build_performance_attribution import day
        for bad in ("2026-02-01T12:30:00", "2026-02-01 00:00:01", "", None, True, 12345, 1.5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    day(bad)

    def test_half_open_adjacent_windows_assign_boundary_event_once(self):
        row = {
            "history_data": [
                {"date": "2026-01-01", "assets": 1000.0},
                {"date": "2026-01-31", "assets": 1100.0},
                {"date": "2026-02-28", "assets": 1350.0},
            ],
            "ledger_data": [
                {"date": "2026-01-31T15:59:59Z", "type": "Deposit", "totalCashFlow": 100.0},
                {"date": "2026-01-31T16:00:00Z", "type": "Deposit", "totalCashFlow": 200.0},
                {"date": "2026-02-01T00:00:00+08:00", "type": "Deposit", "totalCashFlow": 50.0},
            ],
        }
        nav, tx, cats = parse_inputs(row)
        d0, d1, d2 = sorted(nav)
        market = {"assets": {}, "fx": pd.Series([30.0, 30.0, 30.0], index=[d0, d1, d2])}
        w1 = window_pnl(nav, tx, cats, market, d0, d1)
        w2 = window_pnl(nav, tx, cats, market, d1, d2)
        w_all = window_pnl(nav, tx, cats, market, d0, d2)
        self.assertAlmostEqual(w1["external_flow_twd"], 100.0)
        self.assertAlmostEqual(w2["external_flow_twd"], 250.0)
        self.assertAlmostEqual(w1["external_flow_twd"] + w2["external_flow_twd"], w_all["external_flow_twd"])
        self.assertAlmostEqual(w1["actual_pnl_twd"], 0.0)
        self.assertAlmostEqual(w2["actual_pnl_twd"], 0.0)

    def test_empty_and_inverted_intervals_rejected(self):
        a, b = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-08")
        price = pd.Series([10.0, 11.0], index=[a, b])
        fx = pd.Series([30.0, 30.0], index=[a, b])
        tx = [{"date": a, "ticker": "X", "qty": 1.0, "flow": -300.0, "type": "buy"}]
        market = {"assets": {"X": {"price": price, "foreign": True, "splits": [], "bucket": "global_equity", "source": "test"}}, "fx": fx}
        nav = {a: 1000.0, b: 1100.0}
        for start, end in ((a, a), (b, a)):
            with self.subTest(start=start, end=end):
                with self.assertRaisesRegex(ValueError, "interval"):
                    asset_pnl("X", tx, start, end, price, fx, True, [])
                with self.assertRaisesRegex(ValueError, "interval"):
                    window_pnl(nav, tx, {"X": "US"}, market, start, end)

if __name__=="__main__":unittest.main()

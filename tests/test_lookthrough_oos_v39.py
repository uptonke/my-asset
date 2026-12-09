import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_lookthrough import combined_exposure, issuer_concentration
from performance_oos_risk_budget import validate_oos,METHODS

def h(t,w,b="global_equity",c="USD"):
    return {"ticker":t,"weight":w,"market_value_twd":100*w,"bucket":b,"currency":c}
def stock(t,w,ident="",kind="ISIN",country=None,sector=None,exchange=None):
    return {"ticker":t,"weight":w,"id":ident,"id_type":kind,"asset_class":"equity",
            "country":country,"sector":sector,"exchange":exchange}
def snap(f,rows,d="2026-11-25",quality="OFFICIAL_DAILY"):
    return {"fund":f,"as_of":d,"source_quality":quality,"lookthrough_mode":"EQUITY_LOOKTHROUGH","holdings":rows}

class IssuerTests(unittest.TestCase):
    def test_explicit_merge_and_proxy(self):
        rows=[{"key":"ISIN:US02079K3059","name":"Alphabet A","ticker":"GOOGL","direct_pct":3.,"indirect_pct":0.,"total_pct":3.,"source_funds":[]},
              {"key":"CUSIP:02079K107","name":"Alphabet C","ticker":"GOOG","direct_pct":0.,"indirect_pct":4.,"total_pct":4.,"source_funds":["VOO"]},
              {"key":"US:OTHER","name":"Other","ticker":"OTHER","direct_pct":5.,"indirect_pct":0.,"total_pct":5.,"source_funds":[]}]
        r=issuer_concentration(rows)
        self.assertAlmostEqual(r["hhi"],10000*((7/12)**2+(5/12)**2))
        self.assertAlmostEqual(r["confirmed_mapping_pct"],100*7/12)
        self.assertAlmostEqual(r["rows"][0]["total_pct"],7)
        self.assertEqual(r["rows"][0]["source_funds"],["VOO"])
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertIsNone(issuer_concentration([])["hhi"])

class LookthroughTests(unittest.TestCase):
    def setUp(self):
        self.ex={"as_of":"2026-11-26","basis":"RECONSTRUCTED_LEDGER",
            "holdings":[h("VOO",.4),h("QQQ",.2),h("NVDA",.1),h("UNKNOWN",.1),
                        h("__TWD_CASH__",.2,"cash","TWD")]}
        self.snap={"VOO":snap("VOO",[stock("NVDA",.1,"US67066G1040",country="UNITED STATES",sector="INFORMATION TECHNOLOGY"),
                                      stock("AAPL",.8,"US0378331005",country="United States",sector="Information Technology")]),
                   "QQQ":snap("QQQ",[stock("NVDA",.2,"67066G104","CUSIP"),
                                       stock("AAPL",.8,"037833100","CUSIP")])}
    def test_direct_cusip_isin_and_no_renormalization(self):
        r=combined_exposure(self.ex,self.snap)
        n=next(x for x in r["rows"] if x["ticker"]=="NVDA")
        self.assertAlmostEqual(n["direct_pct"],10)
        self.assertAlmostEqual(n["indirect_pct"],8)
        self.assertAlmostEqual(n["total_pct"],18)
        self.assertEqual(n["sector"],"Information Technology")
        self.assertEqual(n["country"],"United States")
        self.assertAlmostEqual(r["mapped_equity_pct"],66)
        self.assertAlmostEqual(r["unmapped_pct"],14)
        self.assertAlmostEqual(r["non_equity_pct"],20)
        self.assertAlmostEqual(r["mapped_equity_hhi"],10000*((18/66)**2+(48/66)**2))
        self.assertAlmostEqual(sum(x["portfolio_pct"] for x in r["sector"]),66)
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
    def test_future_and_stale_snapshots(self):
        self.snap["VOO"]["as_of"]="2026-11-27"
        r=combined_exposure(self.ex,self.snap)
        self.assertAlmostEqual(r["mapped_equity_pct"],20)
        self.assertAlmostEqual(r["unmapped_pct"],60)
        self.snap["VOO"]["as_of"]="2026-07-31"
        r=combined_exposure(self.ex,self.snap)
        self.assertIn("STALE:VOO",r["warnings"])
    def test_invalid_weights_and_conflicting_country(self):
        self.snap["VOO"]["holdings"][0]["weight"]=.9
        r=combined_exposure(self.ex,self.snap)
        self.assertTrue(any(x["reason"]=="INVALID_EQUITY_WEIGHTS" for x in r["unmapped"]))
        self.snap["VOO"]["holdings"][0]["weight"]=.1
        self.snap["QQQ"]["holdings"][0]["country"]="Canada"
        r=combined_exposure(self.ex,self.snap)
        self.assertEqual(next(x for x in r["rows"] if x["ticker"]=="NVDA")["country"],"Unknown")

class HistoricalSnapshotTests(unittest.TestCase):
    def test_archive_selection_rejects_future_observation(self):
        from datetime import date
        from tempfile import TemporaryDirectory
        import json
        from performance_holdings_archive import select_snapshots
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"latest";root.mkdir()
            archive=root.parent/"archive"/"2026-12-05";archive.mkdir(parents=True)
            old=snap("QQQ",[stock("NVDA",1.,"US67066G1040")],d="2026-12-04")
            old.update(fetched_at="2026-12-05T01:00:00Z",source="fixture")
            (archive/"QQQ.json").write_text(json.dumps(old))
            newer=dict(old,as_of="2026-12-05",fetched_at="2026-12-05T02:00:00Z")
            (archive/"QQQ.variant.json").write_text(json.dumps(newer))
            (root/"QQQ.json").write_text(json.dumps(dict(old,as_of="2026-12-07",fetched_at="2026-12-08T00:00:00Z")))
            chosen,audit=select_snapshots(date(2026,12,5),root)
            self.assertEqual(chosen["QQQ"]["as_of"],"2026-12-05")
            self.assertEqual(next(x for x in audit if x["ticker"]=="QQQ")["selection"],"ARCHIVE")
            (archive/"QQQ.variant.json").write_text(json.dumps(dict(newer,fetched_at="2026-12-06T00:00:00Z")))
            chosen,_=select_snapshots(date(2026,12,5),root)
            self.assertEqual(chosen["QQQ"]["as_of"],"2026-12-04")
    def test_direct_tw_master_and_conflict(self):
        ex={"as_of":"2026-12-05","basis":"fixture","holdings":[dict(h("2317",.5,"taiwan_equity","TWD"),category="台股",instrument_id="2317.TW"),h("00981A",.5,"taiwan_equity","TWD")]}
        s={"00981A":snap("00981A",[stock("2317",1.,country="Taiwan")])}
        r=combined_exposure(ex,s)
        self.assertEqual(r["rows"][0]["key"],"ISIN:TW0002317005")
        self.assertAlmostEqual(r["rows"][0]["total_pct"],100)
        self.assertEqual(r["direct_identity_audit"][0]["status"],"MASTER_MATCH_RESEARCH_ONLY")
        s["00981A"]["holdings"][0].update(id="TW0002382009")
        r=combined_exposure(ex,s)
        self.assertEqual(r["unmapped"][0]["reason"],"DIRECT_EQUITY_IDENTITY_CONFLICT")

class OOSTests(unittest.TestCase):
    def setUp(self):
        self.hs=[h("A",.15),h("B",.15),h("C",.15),h("D",.15),h("TW",.1,"taiwan_equity","TWD"),
                 h("BTC",.1,"crypto"),h("GLD",.05,"gold"),h("BOXX",.1,"cash"),h("__TWD_CASH__",.05,"cash","TWD")]
        self.ex={"holdings":self.hs}
        rng=np.random.default_rng(91);x=rng.normal(.001,.012,(77,len(self.hs)));x[:,-1]=0
        self.r=pd.DataFrame(x,index=pd.date_range("2024-01-03",periods=77,freq="7D"),columns=[v["ticker"] for v in self.hs])
    def test_no_lookahead_and_same_dates(self):
        r=validate_oos(self.ex,self.r)
        self.assertEqual(r["status"],"RESEARCH_ONLY")
        self.assertEqual(r["fold_count"],5)
        self.assertEqual(r["evaluation_weeks"],25)
        self.assertEqual(set(r["aggregates"]),set(METHODS))
        f=r["folds"][0]
        self.assertLess(f["train_end"],f["execution_date"])
        self.assertLess(f["execution_date"],f["test_start"])
        other=self.r.copy();other.iloc[52:]*=1.7
        pd.testing.assert_frame_equal(self.r.iloc[:52],other.iloc[:52],check_exact=True)
        rr=validate_oos(self.ex,other)
        for m in METHODS:
            a=f["methods"][m]["signal_weights"]
            b=rr["folds"][0]["methods"][m]["signal_weights"]
            self.assertEqual(a is None,b is None)
            if a is not None:
                self.assertEqual(set(a),set(b))
                # SLSQP/BLAS roundoff is not lookahead: allow at most 0.0001 pp.
                np.testing.assert_allclose([a[t] for t in sorted(a)],[b[t] for t in sorted(a)],rtol=0,atol=1e-6)
            self.assertEqual(r["aggregates"][m]["observations"],25)
            self.assertLessEqual(r["aggregates"][m]["net_return_pct"],r["aggregates"][m]["gross_return_pct"]+1e-7)
            self.assertAlmostEqual(sum(x["risk_pct"] for x in r["aggregates"][m]["realized_gross_risk"]),100.)
        self.assertTrue(any(f["methods"]["minimum_variance"]["signal_weights"] is not None for f in r["folds"]))
    def test_initial_not_current_weights_and_gap(self):
        r=validate_oos(self.ex,self.r.iloc[:57])
        ex={"holdings":[{**x,"weight":0.} for x in self.hs]}
        rr=validate_oos(ex,self.r.iloc[:57])
        self.assertEqual(r["initial_weights"],rr["initial_weights"])
        self.assertEqual(validate_oos(self.ex,self.r.iloc[:56])["status"],"INSUFFICIENT_SAMPLE")
        with self.assertRaises(ValueError):validate_oos(self.ex,self.r.drop(self.r.index[10]))
class OOSExtensionTests(OOSTests):
    def test_matched_sensitivity_dates(self):
        from performance_oos_extensions import sensitivity
        r=sensitivity(self.ex,self.r)
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertEqual(r["valid_variants"],9)
        self.assertEqual(r["evaluation_weeks"],25)
        self.assertEqual({(v["start"],v["end"],v["evaluation_weeks"]) for v in r["variants"] if v["status"]=="RESEARCH_ONLY"},
                         {(r["start"],r["end"],25)})
        self.assertEqual(next(v for v in r["variants"] if v["id"]=="training_104")["status"],"INSUFFICIENT_SAMPLE")
        self.assertFalse(r["execution_permission"])
        self.assertEqual(r["robustness"]["risk_budget"]["net_return_pct"]["count"],9)
    def test_final_lone_week_and_initial_no_lookahead(self):
        r=validate_oos(self.ex,self.r.iloc[:62],evaluation_offset=52,holding_weeks=8,allow_partial_final=True,initial_method="minimum_variance")
        changed=self.r.iloc[:62].copy();changed.iloc[52:]*=2
        rr=validate_oos(self.ex,changed,evaluation_offset=52,holding_weeks=8,allow_partial_final=True,initial_method="minimum_variance")
        self.assertEqual(r["evaluation_weeks"],10)
        np.testing.assert_allclose(list(r["initial_weights"].values()),list(rr["initial_weights"].values()),atol=1e-7,rtol=0)
        self.assertEqual(r["end"],str(changed.index[-1].date()))
    def test_ledger_universe_future_and_sold(self):
        from performance_oos_extensions import ledger_universe
        def event(t,d,q):
            return {"ticker":t,"date":pd.Timestamp(d),"qty":q,"type":"buy" if q>0 else "sell","category":"美股"}
        tx=[event("OLD","2024-01-01",1),event("OLD","2024-03-01",-1),event("NEW","2024-04-01",1)]
        market={"assets":{t:{"bucket":"global_equity","currency":"USD"} for t in ("OLD","NEW")}}
        a=ledger_universe(tx,pd.Timestamp("2024-02-01"),market)
        self.assertEqual([h["ticker"] for h in a],["OLD","__TWD_CASH__"])
        b=ledger_universe(tx,pd.Timestamp("2024-04-01"),market)
        self.assertEqual([h["ticker"] for h in b],["__TWD_CASH__"])
        c=ledger_universe(tx,pd.Timestamp("2024-05-01"),market)
        self.assertEqual([h["ticker"] for h in c],["NEW","__TWD_CASH__"])
        self.assertEqual(a,ledger_universe(tx[:1],pd.Timestamp("2024-02-01"),market))
    def test_missing_historical_mark_blocks_entire_fold(self):
        from performance_oos_extensions import validate_ledger_cohorts
        tx=[{"ticker":"A","date":pd.Timestamp("2023-01-01"),"qty":1,"type":"buy","category":"美股"}]
        market={"assets":{"A":{"bucket":"global_equity","currency":"USD"}}}
        with patch("performance_oos_extensions.mark",side_effect=ValueError("missing")):
            r=validate_ledger_cohorts({"cutoff":"2025-01-01"},tx,market,weeks=57)
        self.assertEqual(r["candidate_folds"],1)
        self.assertEqual(r["valid_folds"],0)
        self.assertIn("MISSING_HISTORICAL_MARK",r["folds"][0]["reason"])

class ExecutionProjectionTests(unittest.TestCase):
    def setup_policy(self):
        # Simple exact test: first asset <= 50%, long-only, sum=1.
        return np.array([[1.,0.,0.]]),np.array([.5]),[(0.,1.)]*3,["first_max"],["A","B","C"]

    def test_partial_projection_and_legacy_reject(self):
        from performance_oos_risk_budget import execution_target
        before=np.array([.6,.3,.1]);target=np.array([.2,.4,.4])
        w,status,d=execution_target(before,target,.15,*self.setup_policy(),mode="project")
        self.assertEqual(status,"REBALANCED_PROJECTED")
        self.assertAlmostEqual(np.abs(w-before).sum()/2,.15)
        self.assertLessEqual(w[0],.5+1e-7)
        self.assertAlmostEqual(w.sum(),1.)
        self.assertAlmostEqual(d["minimum_required_turnover_pct"],10.)
        self.assertAlmostEqual(d["target_turnover_pct"],40.)
        self.assertAlmostEqual(d["target_distance_pct"],25.)
        self.assertEqual(d["executed_policy_violations"],[])
        self.assertIn("TARGET_TURNOVER_EXCEEDS_CAP",d["reason_codes"])
        rejected,status,_=execution_target(before,target,.15,*self.setup_policy())
        self.assertIsNone(rejected)
        self.assertEqual(status,"HOLD_EXECUTION_CONSTRAINT")

    def test_hard_cap_never_relaxed(self):
        from performance_oos_risk_budget import execution_target
        before=np.array([.8,.1,.1]);target=np.array([.4,.3,.3])
        w,status,d=execution_target(before,target,.10,*self.setup_policy(),mode="project")
        self.assertIsNone(w)
        self.assertEqual(status,"HOLD_NO_FEASIBLE_EXECUTION")
        self.assertAlmostEqual(d["minimum_required_turnover_pct"],30.)
        self.assertIn("MINIMUM_TURNOVER_EXCEEDS_CAP",d["reason_codes"])

    def test_missing_signal_no_invented_trade(self):
        from performance_oos_risk_budget import execution_target
        w,status,d=execution_target(np.array([.6,.3,.1]),None,.15,*self.setup_policy(),mode="project")
        self.assertIsNone(w)
        self.assertEqual(status,"HOLD_NO_SIGNAL")
        self.assertAlmostEqual(d["minimum_required_turnover_pct"],10.)

    def test_valid_target_unchanged(self):
        from performance_oos_risk_budget import execution_target
        before=np.array([.4,.3,.3]);target=np.array([.45,.3,.25])
        w,status,d=execution_target(before,target,.1,*self.setup_policy(),mode="project")
        np.testing.assert_array_equal(w,target)
        self.assertEqual(status,"REBALANCED")
        self.assertEqual(d["target_distance_pct"],0.)

    def test_projection_no_future_return_access_and_cost(self):
        from run_constrained_optimizer import POLICY,constraint_matrix,feasibility
        fixture=OOSTests();fixture.setUp()
        ex=fixture.ex;ret=fixture.r.iloc[:57].copy()
        legacy=validate_oos(ex,ret)
        projected=validate_oos(ex,ret,execution_mode="project")
        changed=ret.copy();changed.iloc[53:]*=3
        altered=validate_oos(ex,changed,execution_mode="project")
        self.assertEqual((legacy["start"],legacy["end"],legacy["initial_weights"]),
                         (projected["start"],projected["end"],projected["initial_weights"]))
        cols=list(ret.columns);buckets={h["ticker"]:h["bucket"] for h in ex["holdings"]}
        A,b,bounds,_=constraint_matrix(cols,buckets,POLICY)
        for m in METHODS:
            a=projected["folds"][0]["methods"][m];z=altered["folds"][0]["methods"][m]
            self.assertEqual(a["status"],z["status"])
            self.assertLessEqual(a["turnover_pct"],10.+1e-5)
            if a["execution_weights"] is not None:
                w=[a["execution_weights"][t] for t in cols]
                np.testing.assert_allclose(w,[z["execution_weights"][t] for t in cols],atol=1e-6,rtol=0)
                self.assertTrue(feasibility(w,A,b,bounds))
                self.assertGreaterEqual(a["cost_pct"],0)
        self.assertEqual(legacy["aggregates"]["buy_hold"]["net_return_pct"],projected["aggregates"]["buy_hold"]["net_return_pct"])

class OOSCoverageTests(unittest.TestCase):
    def test_verified_listing_not_first_quote(self):
        from performance_oos_coverage import eligible_cohort
        hs=[h("00981A",.5,"taiwan_equity","TWD"),h("OTHER",.5,"taiwan_equity","TWD")]
        market={"assets":{"00981A":{"instrument_id":"00981A.TW","currency":"TWD"},
                          "OTHER":{"instrument_id":"OTHER.TW","currency":"TWD","price":pd.Series([10],index=[pd.Timestamp("2026-01-01")])}}}
        inc,exc=eligible_cohort(hs,market,pd.date_range("2025-01-01",periods=53,freq="7D"))
        self.assertEqual([x["ticker"] for x in inc],["OTHER"])
        self.assertEqual(exc[0]["listing_date"],"2025-05-27")
        inc,exc=eligible_cohort(hs,market,pd.date_range("2025-06-01",periods=53,freq="7D"))
        self.assertEqual(len(inc),2);self.assertEqual(exc,[])
    def test_missing_test_mark_does_not_exclude(self):
        from performance_oos_coverage import inspect_marks,latest_contiguous
        hs=[h("A",1.)]
        dates=pd.date_range("2024-01-05",periods=5,freq="7D")
        def mocked(t,m,fx,d):
            if d==dates[2]:raise ValueError("missing")
            return 100+dates.get_loc(d)
        with patch("performance_oos_coverage.mark",side_effect=mocked):
            frame,issues,_=inspect_marks(hs,{"assets":{"A":{}},"fx":None},dates)
        self.assertEqual(len(issues),1)
        self.assertEqual(list(frame.columns),["A"])
        self.assertEqual(len(latest_contiguous(frame)),1)
    def test_adjusted_source_no_close_fallback(self):
        from performance_oos_coverage import matched_proxy
        ex={"holdings":[h("A",.5),h("FUND",.5,"taiwan_equity","TWD")]}
        m={"assets":{"A":{"price":pd.Series([100.]),"adjusted_status":"UNAVAILABLE"},
                     "FUND":{"fund":True}}}
        r=matched_proxy(ex,m,pd.date_range("2024-01-05",periods=60,freq="7D"))
        self.assertEqual(r["reason"],"ADJUSTED_SOURCE_UNAVAILABLE")
        self.assertEqual(r["excluded"][0]["ticker"],"FUND")
    def test_extended_104_insufficient_and_26_available(self):
        from performance_oos_coverage import window_results
        fixture=OOSTests();fixture.setUp()
        rows=window_results(fixture.ex,fixture.r)
        self.assertEqual([r["status"] for r in rows],["RESEARCH_ONLY","RESEARCH_ONLY","INSUFFICIENT_SAMPLE"])
        self.assertEqual(rows[0]["rmse_required"],46)
        self.assertGreaterEqual(rows[0]["evaluation_weeks"],20)
        self.assertIsNotNone(rows[0]["aggregates"]["risk_budget"].get("realized_budget_rmse_pp"))
    def test_matched_proxy_same_dates_and_separate_returns(self):
        from performance_oos_coverage import matched_proxy
        fixture=OOSTests();fixture.setUp()
        dates=pd.date_range("2024-01-05",periods=58,freq="7D")
        assets={}
        for i,holding in enumerate(fixture.hs):
            t=holding["ticker"]
            if t=="__TWD_CASH__":continue
            p=pd.Series(np.cumprod(1+fixture.r[t].iloc[:58].to_numpy()),index=dates)
            assets[t]={"price":p,"adjusted_price":p*(1.001**np.arange(len(p))),
                       "adjusted_status":"PROVIDER_ADJUSTED_PROXY"}
        with patch("performance_oos_coverage.mark",side_effect=lambda t,m,fx,d:float(m["price"].loc[d])):
            result=matched_proxy(fixture.ex,{"assets":assets,"fx":None},dates)
        self.assertEqual(result["common_weeks"],57)
        row=next(r for r in result["windows"] if r["training_weeks"]==52)
        self.assertEqual(row["status"],"RESEARCH_ONLY")
        self.assertNotEqual(row["price"]["buy_hold"]["net_return_pct"],row["adjusted_proxy"]["buy_hold"]["net_return_pct"])

class FundRecoveryDynamicTests(unittest.TestCase):
    def test_fund_candidate_overlap_and_conflict(self):
        from performance_fund_recovery import recover
        dates=pd.date_range("2024-01-01",periods=12)
        ref=pd.Series(np.arange(7.,12.),index=dates[-5:])
        candidate=pd.Series(np.arange(12.,dtype=float),index=dates)+1
        candidate.iloc[-5:]=ref.to_numpy()
        provenance={}
        got,audit=recover("安聯台灣科技",ref,dates[0],chart=lambda *a:(candidate,{},"TWD"),provenance=provenance)
        self.assertEqual(len(got),12)
        self.assertEqual(set(provenance),set(dates[:7]))
        self.assertTrue(all(s.startswith("Yahoo chart") for s in provenance.values()))
        self.assertEqual(audit[0]["status"],"VERIFIED")
        bad=candidate.copy();bad.iloc[-1]*=2
        got,audit=recover("安聯台灣科技",ref,dates[0],chart=lambda *a:(bad,{},"TWD"))
        pd.testing.assert_series_equal(got,ref)
        self.assertTrue(all(x["status"]=="REJECTED" for x in audit))
    def test_sitca_exact_name_currency(self):
        from performance_fund_recovery import parse_sitca_nav
        csv="日期,基金名稱,基金淨值,幣別,基金統編,基金代號\n20250102,安聯台灣科技基金,123,TWD,111,ABC\n"
        r=parse_sitca_nav(csv.encode(),"安聯台灣科技")
        self.assertEqual(r.iloc[0],123.)
        with self.assertRaises(ValueError):parse_sitca_nav(csv.replace("TWD","USD").encode(),"安聯台灣科技")
    def test_exit_counts_and_infeasible_hold(self):
        from performance_dynamic_oos import transition
        from performance_oos_risk_budget import initial_weights
        fixture=OOSTests();fixture.setUp()
        buckets={h["ticker"]:h["bucket"] for h in fixture.hs}
        cols=list(buckets);w=initial_weights(cols,buckets)
        market={"assets":{t:{"bucket":b} for t,b in buckets.items()}}
        before=dict(zip(cols,map(float,w)))
        old=max((t for t in cols if buckets[t]=="global_equity"),key=before.get)
        self.assertGreater(before[old],.01)
        target_cols=[t for t in cols if t!=old]
        target=dict(zip(target_cols,initial_weights(target_cols,{t:buckets[t] for t in target_cols})))
        rates={g:10 for g in set(buckets.values())}
        result,status,d,_,_=transition({"weights":before},target,market,.001,rates)
        self.assertIsNone(result)
        self.assertIn("MINIMUM_TURNOVER_EXCEEDS_CAP",d["reason_codes"])
        result,status,d,cost,turn=transition({"weights":before},target,market,.5,rates)
        self.assertIsNotNone(result);self.assertAlmostEqual(result[old],0)
        self.assertGreaterEqual(turn,before[old]-1e-7);self.assertGreater(cost,0.)
    def test_linked_nav_and_missing_held_mark_stops_all(self):
        from performance_dynamic_oos import dynamic_oos
        fixture=OOSTests();fixture.setUp()
        hs=fixture.hs
        dates=pd.date_range("2024-01-05",periods=73,freq="7D")
        px={h["ticker"]:pd.Series(np.cumprod(1+fixture.r[h["ticker"]].iloc[:73].to_numpy()),index=dates) for h in hs}
        market={"assets":{h["ticker"]:{"bucket":h["bucket"],"currency":h["currency"]} for h in hs},"fx":None}
        def eligible(tx,m,d):
            frame=pd.DataFrame({t:v.loc[d] for t,v in px.items()},index=d)
            return hs,frame.pct_change(fill_method=None).iloc[1:],[]
        tx=[{"date":dates[0],"type":"buy","ticker":"A","qty":1}]
        def quote(t,m,fx,d):
            if d==dates[63]:raise ValueError("missing")
            return float(px[t].loc[d])
        with patch("performance_dynamic_oos.eligible_at_signal",side_effect=eligible),patch("performance_dynamic_oos.mark",side_effect=quote):
            r=dynamic_oos({"cutoff":str(dates[-1].date())},tx,market,weeks=72,training_weeks=52)
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertIn("HELD_MARK_MISSING",r["stop_reason"])
        self.assertEqual(r["end"],str(dates[62].date()))
        for m in METHODS:
            self.assertEqual(r["aggregates"][m]["observations"],10)
            self.assertAlmostEqual(r["aggregates"][m]["net_return_pct"],(r["nav_path"][-1][m]-1)*100)

class EmergencyClosureTests(unittest.TestCase):
    def test_october_typhoon_valuation_and_missing_open_session(self):
        from performance_calendar import required_session,fund_holiday_calendar
        from performance_portfolio_risk import mark
        from performance_coverage import CoverageIssue
        a,b,c=pd.to_datetime(["2026-10-22","2026-10-23","2026-10-27"])
        self.assertEqual(required_session("XTAI",b),a)
        self.assertEqual(fund_holiday_calendar("安聯台灣科技",b),"XTAI")
        m={"price":pd.Series([757.64,742.91],index=[a,c]),"fund":True,
           "foreign":False,"currency":"TWD","instrument_id":"ACDD04-NTDEQ0004",
           "splits":[],"bucket":"taiwan_equity"}
        self.assertAlmostEqual(mark("安聯台灣科技",m,None,b),757.64)
        self.assertAlmostEqual(mark("安聯台灣科技",m,None,c),742.91)
        m["price"]=m["price"].loc[:a]
        with self.assertRaises(CoverageIssue):
            mark("安聯台灣科技",m,None,c)
    def test_closed_market_cannot_trade_previous_mark(self):
        from performance_dynamic_oos import closed_trade_tickers
        d=pd.Timestamp("2026-10-23")
        market={"assets":{"TW":{"calendar":"XTAI"},"US":{"calendar":"XNYS"},"F":{"fund":True}}}
        before={"TW":.2,"US":.5,"F":.1,"__TWD_CASH__":.2}
        after={"TW":.15,"US":.6,"F":.05,"__TWD_CASH__":.2}
        self.assertEqual(closed_trade_tickers(before,after,0.,market,d),["F","TW"])
        self.assertEqual(closed_trade_tickers(before,before,0.,market,d),[])
        self.assertEqual(closed_trade_tickers(before,after,0.,market,pd.Timestamp("2026-10-27")),[])
        self.assertEqual(closed_trade_tickers(before,before,.001,market,d),["F","TW"])

class TWSEClosureRecoveryTests(unittest.TestCase):
    def test_exact_open_mark_recovery_and_closed_row_removal(self):
        from performance_twse_recovery import reconcile_closure
        dates=pd.to_datetime(["2026-10-14","2026-10-15","2026-10-16","2026-10-19","2026-10-20","2026-10-21","2026-10-22","2026-10-27"])
        official=pd.Series(np.arange(10.,18.),index=dates)
        d=pd.Timestamp("2026-10-23");prior=pd.Timestamp("2026-10-22")
        px=official.drop(prior);px.loc[d]=99.;px=px.sort_index()
        fixed,audit=reconcile_closure(px,official,d)
        pd.testing.assert_series_equal(fixed,official)
        self.assertTrue(audit["restored_exact_session"])
        self.assertTrue(audit["removed_closed_row"])
        with self.assertRaisesRegex(ValueError,"overlap/basis"):reconcile_closure(px*2,official,d)
        with self.assertRaisesRegex(ValueError,"evidence"):reconcile_closure(px,official.drop(prior),d)
    def test_twse_month_identity(self):
        from performance_twse_recovery import parse_month
        data={"stat":"OK","title":"115年10月 00981A 主動統一台股增長","fields":["日期","收盤價"],
              "data":[["115/10/22","28.19"]]}
        s=parse_month(data,"00981A",pd.Timestamp("2026-10-01"))
        self.assertAlmostEqual(s.iloc[0],28.19)
        with self.assertRaises(ValueError):parse_month(data,"0050",pd.Timestamp("2026-10-01"))
    def test_no_raw_close_as_adjusted(self):
        from performance_twse_recovery import recover_closures
        dates=pd.to_datetime(["2026-10-14","2026-10-15","2026-10-16","2026-10-19","2026-10-20","2026-10-21","2026-10-22","2026-10-27"])
        official=pd.Series(np.arange(10.,18.),index=dates)
        prior=pd.Timestamp("2026-10-22");closed=pd.Timestamp("2026-10-23")
        px=official.drop(prior);px.loc[closed]=99.;px=px.sort_index()
        fixed,adj,audit=recover_closures("00981A",px,px*.9,dates[0],fetch=lambda *a:official)
        self.assertIn(prior,fixed.index);self.assertNotIn(prior,adj.index)
        self.assertNotIn(closed,adj.index)
        self.assertEqual(audit[0]["status"],"VERIFIED")

class MatchedResearchTests(unittest.TestCase):
    def test_calendar_defer_and_reject(self):
        from performance_matched_research import scheduled_day
        d=pd.Timestamp("2026-10-23")
        m={"assets":{"TW":{"calendar":"XTAI"},"US":{"calendar":"XNYS"}}}
        self.assertIsNone(scheduled_day(m,["TW","US"],d,d+pd.Timedelta(days=7),"reject"))
        self.assertEqual(scheduled_day(m,["TW","US"],d,d+pd.Timedelta(days=7),"defer"),pd.Timestamp("2026-10-27"))
    def test_matched_prefix_and_initial(self):
        from performance_matched_research import matched_report
        def run(n):
            return {"start":"2026-01-02","initial_weights":{"A":1.},"evaluation_weeks":n,
                    "nav_path":[{"date":str(d.date()),**{m:1+i*.01 for m in METHODS}}
                                for i,d in enumerate(pd.date_range("2026-01-02",periods=n+1,freq="7D"))]}
        a,b=run(3),run(2)
        r=matched_report({"a":a,"b":b})
        self.assertEqual(r["evaluation_weeks"],2)
        self.assertAlmostEqual(r["comparison"]["a"]["buy_hold"]["net_return_pct"],2)
        b["initial_weights"]={"B":1.}
        with self.assertRaisesRegex(ValueError,"initial"):matched_report({"a":a,"b":b})
    def test_risk_bridge_identity(self):
        from performance_matched_research import bridge_rows,GROUPS
        budget=np.array([.4,.2,.15,.15,.1])
        sig=budget+np.array([.01,-.01,0,0,0]);exe=sig+np.array([0,.02,-.02,0,0]);drift=exe+np.array([0,0,.01,-.01,0])
        actual=drift+np.array([.02,-.02,0,0,0])
        r=bridge_rows([{"signal":sig,"execution":exe,"drift":drift}],dict(zip(GROUPS,actual*100)),budget)
        self.assertEqual(r["status"],"RESEARCH_ONLY")
        for g in r["groups"]:
            self.assertAlmostEqual(g["realized_pct"]-g["budget_pct"],sum(g[k] for k in ("signal_gap_pp","execution_gap_pp","drift_gap_pp","realization_residual_pp")))
    def test_collapse_week_group_identity(self):
        from performance_matched_research import collapse_week
        s={"net":[.1,.2],"gross":[.1,.2],"groups":[[.1,0,0,0,0],[0,.2,0,0,0]]}
        collapse_week(s,0)
        self.assertAlmostEqual(s["net"][0],.32)
        self.assertAlmostEqual(sum(s["groups"][0]),.32)
    def test_deferred_experiment_preserves_weekly_nav_and_common_dates(self):
        from performance_matched_research import proxy_holdings,run_experiment,matched_report
        from performance_oos_risk_budget import initial_weights
        hs=proxy_holdings();cols=[h["ticker"] for h in hs]
        buckets={h["ticker"]:h["bucket"] for h in hs}
        initial=dict(zip(cols,map(float,initial_weights(cols,buckets))))
        signal=pd.Timestamp("2026-10-16")
        dates=pd.date_range(signal-pd.Timedelta(weeks=26),signal+pd.Timedelta(weeks=5),freq="7D")
        assets={h["ticker"]:{"bucket":h["bucket"],"currency":h["currency"],
                  "calendar":"XTAI" if h["ticker"]=="0050" else None if h["bucket"]=="crypto" else "XNYS"}
                for h in hs if h["ticker"]!="__TWD_CASH__"}
        market={"assets":assets,"fx":None}
        rng=np.random.default_rng(42)
        train=pd.DataFrame(rng.normal(.001,.01,(26,len(cols))),index=dates[1:27],columns=cols)
        train["__TWD_CASH__"]=0.
        def returns(states,market,a,b):
            return {t:(0. if t=="__TWD_CASH__" else 1.001**((b-a).days)-1)
                    for s in states.values() for t,w in s["weights"].items() if w>0}
        with patch("performance_matched_research.week_returns",side_effect=returns),patch("performance_matched_research.mark",return_value=100.),patch("performance_matched_research.signal_target",return_value=initial):
            a=run_experiment(market,dates,signal,initial,lambda d:(hs,train,[]),training_weeks=26,mode="defer")
            b=run_experiment(market,dates,signal,initial,lambda d:(hs,train,[]),training_weeks=26,mode="reject")
        self.assertEqual(a["evaluation_weeks"],5)
        self.assertEqual(b["evaluation_weeks"],5)
        self.assertEqual(a["folds"][0]["actual_execution"],"2026-10-27")
        self.assertIsNone(b["folds"][0]["actual_execution"])
        self.assertAlmostEqual(a["aggregates"]["buy_hold"]["net_return_pct"],b["aggregates"]["buy_hold"]["net_return_pct"],places=9)
        self.assertEqual(matched_report({"defer":a,"reject":b})["evaluation_weeks"],5)
    def test_policy_universe_feasible(self):
        from performance_matched_research import proxy_holdings
        from performance_oos_risk_budget import initial_weights
        hs=proxy_holdings();cols=[h["ticker"] for h in hs]
        w=initial_weights(cols,{h["ticker"]:h["bucket"] for h in hs})
        self.assertAlmostEqual(w.sum(),1.)
        self.assertGreaterEqual(w[cols.index("GLDM")],.03-1e-7)

class ObjectiveStatisticalTests(unittest.TestCase):
    def test_objective_projection_never_worsens_l1_or_cap(self):
        from performance_matched_research import proxy_holdings
        from performance_objective_execution import objective_transition
        from performance_dynamic_oos import signal_target
        from performance_oos_risk_budget import initial_weights
        from performance_currency_rebalance import GROUPS
        hs=proxy_holdings();cols=[h["ticker"] for h in hs];b={h["ticker"]:h["bucket"] for h in hs}
        before=dict(zip(cols,map(float,initial_weights(cols,b))))
        market={"assets":{t:{"bucket":g} for t,g in b.items()}}
        train=pd.DataFrame(np.random.default_rng(71).normal(0,.03,(52,len(cols))),columns=cols)
        train["__TWD_CASH__"]=0.
        budget=np.array([.4,.2,.15,.15,.1]);rates={g:10 for g in GROUPS}
        for method in ("risk_budget","minimum_variance"):
            target=signal_target(hs,train,method,budget)
            w,status,d,cost,turn=objective_transition({"weights":before},target,market,.05,rates,train,method,budget)
            self.assertIsNotNone(w);self.assertLessEqual(turn,.05+1e-7)
            self.assertAlmostEqual(sum(w.values()),1.)
            if "executed_objective" in d:self.assertLessEqual(d["executed_objective"],d["l1_objective"]+1e-10)
    def test_paired_bridge_and_bootstrap(self):
        from performance_statistical_research import bootstrap_pair,risk_bridge
        rng=np.random.default_rng(4);budget=np.array([.4,.2,.15,.15,.1])
        z=rng.normal(0,.01,(80,5))
        a=[{"net":float(v.sum()),"gross":float(v.sum()),"groups":v.tolist(),
            "phase":"holding","signal":budget.tolist(),"execution":budget.tolist(),"drift":budget.tolist()} for v in z]
        b=[{**r,"net":r["net"]+.001} for r in a];b[0]={**b[0],"drift":None}
        r=risk_bridge(a,b,budget)
        self.assertEqual(r["phases"]["all"]["paired_weeks"],79)
        self.assertAlmostEqual(r["phases"]["all"]["objective"]["identity_error_pp"],0.)
        x=bootstrap_pair(a,b,budget,draws=100)
        self.assertEqual(x,bootstrap_pair(a,b,budget,draws=100))
        self.assertGreater(x["return_delta_pp"],0);self.assertAlmostEqual(x["rmse_delta_pp"],0.)
        self.assertEqual(bootstrap_pair(a[:20],b[:20],budget)["status"],"INSUFFICIENT_SAMPLE")
    def test_pair_rejects_mismatched_dates(self):
        from performance_statistical_research import aligned
        a={"start":"2026-01-02","initial_weights":{"A":1.},"weekly_detail":{"buy_hold":[{"date":"2026-01-09"}]}}
        b={**a,"weekly_detail":{"buy_hold":[{"date":"2026-01-16"}]}}
        with self.assertRaises(ValueError):aligned(a,b,"buy_hold")

class SampleIntegrityTests(unittest.TestCase):
    def test_partial_common_prefix_reports_limiting_branch(self):
        from performance_matched_research import matched_report
        def run(n,stop=None):
            dates=pd.date_range("2026-01-02",periods=n+1,freq="7D")
            return {"start":str(dates[0].date()),"end":str(dates[-1].date()),"status":"PARTIAL_RESEARCH_ONLY" if stop else "RESEARCH_ONLY",
                "initial_weights":{"A":1.},"evaluation_weeks":n,"planned_weeks":5,"stop_reason":stop,
                "nav_path":[{"date":str(d.date()),**{m:1+i*.01 for m in METHODS}} for i,d in enumerate(dates)]}
        a,b=run(5),run(3,"missing quote")
        r=matched_report({"l1":a,"objective":b})
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertEqual(r["evaluation_weeks"],3)
        self.assertEqual(r["limiting_branches"],["objective"])
        self.assertEqual(r["branches"]["l1"]["excluded_after_common_weeks"],2)
        self.assertEqual(r["branches"]["objective"]["stop_reason"],"missing quote")
        self.assertAlmostEqual(r["comparison"]["l1"]["buy_hold"]["net_return_pct"],3.)
        b["evaluation_weeks"]=4
        with self.assertRaisesRegex(ValueError,"NAV length"):matched_report({"l1":a,"objective":b})
        r=matched_report({"l1":a,"objective":{"status":"UNAVAILABLE","reason":"test"}})
        self.assertEqual(r["status"],"UNAVAILABLE")
        self.assertEqual(r["branches"]["objective"]["stop_reason"],"test")
    def test_held_mark_error_identifies_actual_endpoint_and_owners(self):
        from performance_dynamic_oos import week_returns,HeldMarkError
        a,b=pd.Timestamp("2026-10-16"),pd.Timestamp("2026-10-23")
        states={"risk_budget":{"weights":{"A":1.}},"buy_hold":{"weights":{"A":0.}}}
        market={"assets":{"A":{"source":"fixture"}},"fx":None}
        def missing(t,m,fx,d):
            if d==a:raise ValueError("missing start")
            return 100.
        with patch("performance_dynamic_oos.mark",side_effect=missing):
            with self.assertRaises(HeldMarkError) as cm:week_returns(states,market,a,b)
        diag=cm.exception.diagnostic
        self.assertEqual(diag["requested_date"],"2026-10-16")
        self.assertEqual(diag["endpoint"],"start")
        self.assertEqual(diag["methods"],["risk_budget"])
        self.assertEqual(diag["ticker"],"A")
    def test_waiting_stop_retains_completed_prefix_and_failed_fold(self):
        from performance_matched_research import proxy_holdings,run_experiment
        from performance_oos_risk_budget import initial_weights
        hs=proxy_holdings();cols=[h["ticker"] for h in hs]
        buckets={h["ticker"]:h["bucket"] for h in hs}
        initial=dict(zip(cols,map(float,initial_weights(cols,buckets))))
        signal=pd.Timestamp("2026-08-07")
        dates=pd.date_range(signal-pd.Timedelta(weeks=26),signal+pd.Timedelta(weeks=10),freq="7D")
        assets={h["ticker"]:{"bucket":h["bucket"],"currency":h["currency"],
                  "calendar":"XTAI" if h["ticker"]=="0050" else None if h["bucket"]=="crypto" else "XNYS"}
                for h in hs if h["ticker"]!="__TWD_CASH__"}
        market={"assets":assets,"fx":None}
        train=pd.DataFrame(np.random.default_rng(42).normal(.001,.01,(26,len(cols))),columns=cols)
        train["__TWD_CASH__"]=0.
        def returns(states,market,a,b):
            if b==signal+pd.Timedelta(weeks=6):raise ValueError("fixture waiting failure")
            return {t:(0. if t=="__TWD_CASH__" else .001)
                    for s in states.values() for t,w in s["weights"].items() if w>0}
        with patch("performance_matched_research.week_returns",side_effect=returns),patch("performance_matched_research.mark",return_value=100.),patch("performance_matched_research.signal_target",return_value=initial):
            r=run_experiment(market,dates,signal,initial,lambda d:(hs,train,[]),training_weeks=26,detail=True)
        self.assertEqual(r["status"],"PARTIAL_RESEARCH_ONLY")
        self.assertEqual(r["evaluation_weeks"],5)
        self.assertEqual(r["planned_weeks"],10)
        self.assertEqual(r["uncompleted_weeks"],5)
        self.assertEqual(r["stop_detail"]["phase"],"waiting")
        self.assertEqual(r["stop_detail"]["attempted_date"],str((signal+pd.Timedelta(weeks=6)).date()))
        self.assertEqual(len(r["folds"]),2)
        self.assertEqual(len(r["weekly_detail"]["buy_hold"]),5)

if __name__=="__main__":unittest.main()

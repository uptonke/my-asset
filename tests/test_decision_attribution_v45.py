import sys
import unittest
from pathlib import Path
import math
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_decision_attribution import bridge_detail,bridge_report,cashflow_window,trade_report,BRIDGE_KEYS
from performance_actual_reconciliation import dietz
from performance_active_risk import build_active_risk
from build_performance_attribution import close,window_pnl

class BridgeTests(unittest.TestCase):
    def test_exact_three_way_bridge_with_external_flow(self):
        a,b=pd.to_datetime(["2026-04-11","2026-04-18"])
        nav={a:1000.,b:1180.}
        tx=[{"date":a+pd.Timedelta(days=3),"type":"deposit","flow":100.}]
        actual=dietz(nav,tx,a,b)["dietz_return_pct"]
        bf={"start":str(a.date()),"end":str(b.date()),"start_nav_gap_twd":50.,
            "end_nav_gap_twd":70.,"portfolio_return_pct":actual,
            "reconstructed_return_pct":5.,"effects_pp":{"nav_bridge":actual-5.}}
        r=bridge_detail(bf,nav,tx)
        D=1000+100*4/7
        self.assertAlmostEqual(r["components_pp"]["bridge_endpoint_gap"],20/D*100)
        self.assertAlmostEqual(r["components_pp"]["bridge_denominator"],60*(1/D-1/(D-50))*100)
        self.assertAlmostEqual(r["components_pp"]["bridge_linking_method"],60/(D-50)*100-5)
        self.assertAlmostEqual(sum(r["components_pp"].values()),actual-5)
        bf["effects_pp"]["nav_bridge"]+=.1
        with self.assertRaises(ValueError):bridge_detail(bf,nav,tx)

    def test_split_preserves_weekly_te_and_excludes_no_weeks(self):
        dates=pd.date_range("2026-01-03",periods=28,freq="7D")
        nav=dict.fromkeys(dates,1000.)
        extra=dates[-2]+pd.Timedelta(days=5)
        nav[extra]=1000.
        periods=[]
        for i,(a,b) in enumerate(zip(sorted(nav)[:-1],sorted(nav)[1:])):
            p=(-1)**i*.7+.2
            q=.1
            active=p-q
            bridge=active*.7
            parts={"bridge_endpoint_gap":bridge*.8,"bridge_denominator":bridge*.1,"bridge_linking_method":bridge*.1}
            periods.append({"start":str(a.date()),"end":str(b.date()),"portfolio_return_pct":p,
                "benchmark_return_pct":q,"active_return_pp":active,"policy_version":"test",
                "bf_status":"MATCHED_RESEARCH_ONLY","bf_effects_pp":{"allocation:crypto":active-bridge,"nav_bridge":bridge},
                "bf_quality":{"status":"RESEARCH_SCREEN_PASS"},
                "bridge_detail":{"status":"RECONCILED_RESEARCH_ONLY","components_pp":parts,"nav_bridge_pp":bridge}})
        g={"illustrative":{"periods":periods,"approved":False}}
        risk=build_active_risk(nav,g)
        r=bridge_report(g,risk)["illustrative"]
        self.assertEqual(r["complete_weeks"],27)
        self.assertEqual(r["status"],"RESEARCH_ONLY")
        self.assertAlmostEqual(r["bridge_te_identity_error_pp"],0.)
        self.assertAlmostEqual(r["risk"]["tracking_error_annual_pct"],risk["illustrative"]["bf_matched"]["tracking_error_annual_pct"])
        periods[0]["bridge_detail"]={"status":"UNAVAILABLE"}
        r=bridge_report(g,risk)["illustrative"]
        self.assertEqual(r["complete_weeks"],26)
        self.assertEqual(r["status"],"INCOMPLETE_SPLIT")
        self.assertNotIn("risk",r)

class CashFlowTests(unittest.TestCase):
    def test_cash_rollforward_and_external_exclusion(self):
        a,b=pd.to_datetime(["2026-04-11","2026-04-18"])
        nav={a:1000.,b:1160.}
        tx=[{"date":a,"type":"deposit","flow":1000.},
            {"date":a+pd.Timedelta(days=2),"type":"deposit","flow":200.},
            {"date":a+pd.Timedelta(days=4),"type":"withdraw","flow":-50.},
            {"date":b,"type":"income","flow":20.,"cashflow_detail":{"kind":"interest"}},
            {"date":b,"type":"expense","flow":-10.,"cashflow_detail":{"kind":"fee"}}]
        w={"start":str(a.date()),"end":str(b.date()),"actual_pnl_twd":10.,"asset_pnl_twd":0.,
           "explicit_other_cashflow_twd":10.,"unexplained_twd":0.}
        r=cashflow_window(nav,tx,{},w,{})
        self.assertEqual(r["gross_deposits_twd"],200.)
        self.assertEqual(r["gross_withdrawals_twd"],50.)
        self.assertEqual(r["external_pnl_contribution_twd"],0.)
        self.assertAlmostEqual(r["weighted_external_twd"],(200*5-50*3)/7)
        self.assertAlmostEqual(r["closing_cash_twd"],1160.)
        self.assertAlmostEqual(r["cash_identity_error_twd"],0.)
        self.assertAlmostEqual(r["pnl_identity_error_twd"],0.)

class TradeTests(unittest.TestCase):
    def test_execution_matches_pnl_and_forward_mark_not_beyond_nav(self):
        a,d,b=pd.to_datetime(["2026-04-11","2026-04-12","2026-04-26"])
        nav={a:1000.,b:1050.}
        tx=[{"date":a,"type":"deposit","flow":1000.,"ticker":"","qty":0.},
            {"date":d,"type":"buy","ticker":"BTC-USD","qty":2.,"flow":-202.},
            {"date":d+pd.Timedelta(days=7),"type":"sell","ticker":"BTC-USD","qty":-1.,"flow":109.}]
        dates=pd.date_range(a,b+pd.Timedelta(days=30),freq="D")
        prices=pd.Series([100.+i for i in range(len(dates))],index=dates)
        market={"assets":{"BTC-USD":{"price":prices,"foreign":True,"splits":[],"bucket":"crypto","source":"synthetic"}},
                "fx":pd.Series(1.,index=dates)}
        w=window_pnl(nav,tx,{"BTC-USD":"加密貨幣"},market,a,b)
        r=trade_report(nav,tx,market,{"SI":w},close)
        self.assertEqual(r["windows"]["SI"]["status"],"RECONCILED_RESEARCH_ONLY")
        self.assertAlmostEqual(r["windows"]["SI"]["max_abs_identity_error_twd"],0.)
        self.assertEqual(r["events"][0]["horizons"]["28"]["status"],"NOT_MATURED")
        self.assertGreater(r["events"][0]["horizons"]["7"]["directional_return_pct"],0)
        self.assertLess(r["events"][1]["horizons"]["7"]["directional_return_pct"],0)
        self.assertEqual(r["events"][1]["horizons"]["7"]["status"],"RESEARCH_ONLY")
        self.assertEqual(r["events"][1]["horizons"]["7"]["end"],str(b.date()))
        self.assertEqual(r["windows"]["SI"]["horizons"]["7:sell"]["valid"],1)
        # The same market has future prices, but a NAV cutoff one day earlier
        # must prevent the sell's 7-day outcome from being computed.
        early=b-pd.Timedelta(days=1)
        early_nav={a:1000.,early:1050.}
        early_w=window_pnl(early_nav,tx,{"BTC-USD":"加密貨幣"},market,a,early)
        early_r=trade_report(early_nav,tx,market,{"SI":early_w},close)
        h=early_r["events"][1]["horizons"]["7"]
        self.assertEqual(h["status"],"NOT_MATURED")
        self.assertNotIn("directional_return_pct",h)
        self.assertNotIn("quote_date",h)
        self.assertEqual(early_r["windows"]["SI"]["horizons"]["7:sell"]["matured_in_window"],0)
        self.assertEqual(early_r["windows"]["SI"]["horizons"]["7:sell"]["valid"],0)
        self.assertIsNone(early_r["windows"]["SI"]["horizons"]["7:sell"]["median_directional_pct"])
        self.assertEqual(early_r["windows"]["SI"]["horizons"]["7:buy"]["valid"],1)
        market["assets"]["BTC-USD"]["fund"]=True
        r=trade_report(nav,tx,market,{"SI":w},close)
        self.assertEqual(r["events"][0]["horizons"]["7"]["status"],"UNAVAILABLE")
        self.assertEqual(r["events"][0]["status"],"MARKED_LEGACY_BASIS")

if __name__=="__main__":unittest.main()

import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_production_diagnostics import endpoint_diagnostics,fund_diagnostics,quality_comparison,benchmark_trade_diagnostics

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

if __name__=="__main__":unittest.main()

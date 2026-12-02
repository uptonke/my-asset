import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_production_diagnostics import endpoint_diagnostics,fund_diagnostics,fund_execution_gate,quality_comparison,benchmark_trade_diagnostics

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

if __name__=="__main__":unittest.main()

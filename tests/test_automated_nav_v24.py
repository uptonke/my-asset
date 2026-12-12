import sys
import unittest
from pathlib import Path
from datetime import datetime
from copy import deepcopy
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from capture_private_nav import make_snapshot,inputs,CaptureBlocked
from build_performance_attribution import parse_inputs
from performance_pit_nav import validate_snapshot,build_pit
from performance_coverage import CoverageIssue
from performance_brinson import build_brinson

class AutomatedNavTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.fromisoformat("2026-07-11T10:15:00+08:00")
        self.row={"history_data":[{"date":"2026-06-27","assets":100.,"cost":50.},{"date":"2026-07-04","assets":100.,"cost":50.}],
                  "ledger_data":[{"date":"2026-07-03","type":"Deposit","totalCashFlow":1000},
                   {"date":"2026-07-03","type":"Buy","ticker":"X","category":"台股","shares":5,"totalCashFlow":-500}]}
        self.p=pd.Series([100.,110.],index=pd.to_datetime(["2026-07-03","2026-07-09"]))
        self.market={"assets":{"X":{"price":self.p,"splits":[],"split_ratios":{},"foreign":False,"bucket":"taiwan_equity",
                         "source":"fixture","calendar":"XTAI","instrument_id":"X.TW","currency":"TWD"}},
                     "fx":pd.Series([32.],index=pd.to_datetime(["2026-07-09"]))}
    def snapshot(self):
        return make_snapshot(self.row,self.now,self.market)
    def test_completed_close_capture_and_immutable_inputs(self):
        original=deepcopy(self.row)
        record=self.snapshot()
        self.assertEqual(record["date"],"2026-07-11")
        self.assertEqual(record["assets"],1050)
        self.assertEqual(record["cost"],500)
        self.assertEqual(record["valuation"]["holdings"][0]["quote_as_of"],"2026-07-09")
        self.assertTrue(record["valuation"]["quote_dates_verified"])
        self.assertFalse(record["valuation"]["quote_timestamps_verified"])
        self.assertEqual(self.row,original)
        _,tx,_=parse_inputs(self.row)
        self.assertEqual(validate_snapshot(record,tx)["capture_mode"],"automated_completed_daily_marks")
        record["valuation"]["holdings"][0]["quote_as_of"]="2026-07-10"
        with self.assertRaisesRegex(ValueError,"session"):validate_snapshot(record,tx)
    def test_duplicate_future_and_same_day(self):
        record=self.snapshot()
        self.row["history_data"].append(record)
        self.assertIsNone(self.snapshot())
        self.row["history_data"].pop()
        self.row["ledger_data"].append({"date":"2026-07-11","type":"Deposit","totalCashFlow":1})
        with self.assertRaisesRegex(CaptureBlocked,"SAME_DAY"):self.snapshot()
        self.row["ledger_data"].pop()
        with self.assertRaisesRegex(CaptureBlocked,"BEFORE_COMPLETED"):make_snapshot(self.row,datetime.fromisoformat("2026-07-11T09:00:00+08:00"),self.market)
    def test_same_day_manual_legacy_upgrade(self):
        legacy={"date":"2026-07-11","assets":999,"cost":500,"valuation":{"version":"v1"}}
        self.row["history_data"].append(legacy)
        original=deepcopy(self.row)
        record=self.snapshot()
        self.assertEqual(record["valuation"]["version"],"v2")
        self.assertEqual(record["superseded_legacy_snapshot"],legacy)
        self.assertEqual(record["assets"],1050)
        self.assertEqual(self.row,original)
        _,tx,_=parse_inputs(self.row)
        self.assertTrue(validate_snapshot(record,tx)["quote_dates_verified"])
        self.row["history_data"][-1]=record
        self.assertIsNone(self.snapshot())
        self.row["history_data"][-1]={**legacy,"valuation":{"version":"v3"}}
        with self.assertRaisesRegex(CaptureBlocked,"UNSUPPORTED_EXISTING_NAV"):self.snapshot()
    def test_public_failure_redacts_private_data(self):
        import capture_private_nav as nav
        issue=CoverageIssue("MISSING_SESSION_PRICE","PRIVATE_TICKER",pd.Timestamp("2026-07-10"),"private data")
        self.assertEqual(nav.public_failure(issue),"MISSING_SESSION_PRICE")
        self.assertEqual(nav.public_failure(CaptureBlocked("NEGATIVE_CASH")),"NEGATIVE_CASH")
        with patch.object(nav,"CAPTURE_STAGE","MARKET_PROVIDER_ERROR"):
            self.assertEqual(nav.public_failure(ValueError("secret token")),"MARKET_PROVIDER_ERROR")
    def test_missing_mark_not_imputed(self):
        self.market["assets"]["X"]["price"]=self.p.iloc[:1]
        with self.assertRaises(CoverageIssue):self.snapshot()
    def test_exact_latest_session_recovery(self):
        from nav_capture_recovery_v246 import recover_exact,recover_capture_market
        expected=pd.Timestamp("2026-07-17")
        dates=pd.bdate_range("2026-07-03","2026-07-16")
        p=pd.Series([100.+i for i in range(len(dates))],index=dates)
        candidate=pd.concat([p,pd.Series([123.],index=[expected])])
        meta={**self.market["assets"]["X"],"price":p}
        calls=[]
        def chart(sym,earliest,**kw):
            calls.append((sym,kw))
            if kw["host"]=="query1.finance.yahoo.com":return p,{},"TWD"
            return candidate,{},"TWD"
        result,audit=recover_exact("X","台股",meta,expected,dates[0],chart=chart)
        self.assertEqual(audit["status"],"RECOVERED")
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[1][1]["expected_timezone"],"Asia/Taipei")
        self.assertEqual(result["price"].loc[expected],123.)
        self.assertEqual(result["nav_quote_recovery"]["expected_session"],"2026-07-17")
        self.assertNotIn(expected,meta["price"].index)
        now=datetime.fromisoformat("2026-07-18T10:15:00+08:00")
        market={**self.market,"assets":{"X":meta},"fx":pd.Series([32.],index=[expected])}
        import capture_private_nav as nav
        recovered,receipts=recover_capture_market(inputs(self.row,now),market,nav.price_kind,chart=chart)
        record=make_snapshot(self.row,now,recovered)
        self.assertTrue(record["valuation"]["quote_dates_verified"])
        self.assertEqual(record["valuation"]["holdings"][0]["quote_recovery"]["source"],"Yahoo chart query2.finance.yahoo.com")
    def test_recovery_rejects_conflict_and_stale(self):
        from nav_capture_recovery_v246 import recover_exact
        expected=pd.Timestamp("2026-07-17")
        dates=pd.bdate_range("2026-07-06","2026-07-16")
        p=pd.Series(100.,index=dates)
        candidate=pd.concat([p,pd.Series([120.],index=[expected])])
        meta={**self.market["assets"]["X"],"price":p}
        for bad in [(candidate,{},"USD"),(candidate,{dates[0]:2.},"TWD"),(candidate*2,{},"TWD")]:
            official_calls=[]
            result,audit=recover_exact("X","台股",meta,expected,dates[0],chart=lambda *a,**kw:bad,official=lambda *a:official_calls.append(a))
            self.assertEqual(audit["status"],"UNRECOVERED")
            self.assertEqual(official_calls,[])
            self.assertNotIn(expected,result["price"].index)
        result,audit=recover_exact("X","台股",meta,expected,dates[0],chart=lambda *a,**kw:(p,{},"TWD"),official=lambda *a:p)
        self.assertEqual(audit["status"],"UNRECOVERED")
        self.assertNotIn(expected,result["price"].index)
    def test_official_raw_recovery_no_splits_only(self):
        from nav_capture_recovery_v246 import recover_exact
        expected=pd.Timestamp("2026-07-17")
        dates=pd.bdate_range("2026-07-06","2026-07-16")
        p=pd.Series(100.,index=dates)
        candidate=pd.concat([p,pd.Series([120.],index=[expected])])
        meta={**self.market["assets"]["X"],"price":p}
        result,audit=recover_exact("X","台股",meta,expected,dates[0],chart=lambda *a,**kw:(p,{},"TWD"),official=lambda *a:candidate)
        self.assertEqual(audit["source"],"TWSE STOCK_DAY")
        self.assertEqual(result["price"].loc[expected],120.)
        split={dates[0]:2.}
        meta={**meta,"splits":list(split),"split_ratios":split}
        result,audit=recover_exact("X","台股",meta,expected,dates[0],chart=lambda *a,**kw:(p,split,"TWD"),official=lambda *a:candidate)
        self.assertEqual(audit["status"],"UNRECOVERED")
        self.assertNotIn(expected,result["price"].index)
    def test_crypto_utc_provider_parsers(self):
        from nav_crypto_recovery_v2410 import fetch_coinbase,fetch_kraken,utc_day,DAY
        day=utc_day(pd.Timestamp("2026-07-17"));end=day+DAY
        cbrows=[[day,95,110,100,105,2],[end,100,115,105,112,1]]
        krrows=[[day,"100","110","95","105.1","102","2",10],
                [end,"105","115","100","112","109","1",2]]
        def cb(url,params):
            self.assertTrue(url.startswith("https://api.exchange.coinbase.com/products/BTC-USD"))
            if url.endswith("/candles"):
                self.assertEqual(params["granularity"],86400)
                return cbrows
            return {"id":"BTC-USD","base_currency":"BTC","quote_currency":"USD"}
        def kr(url,params):
            self.assertEqual(params["pair"],"XBTUSD")
            if url.endswith("AssetPairs"):
                return {"error":[],"result":{"XXBTZUSD":{"altname":"XBTUSD","base":"XXBT","quote":"ZUSD"}}}
            self.assertEqual(params["interval"],1440)
            return {"error":[],"result":{"XXBTZUSD":krrows,"last":end}}
        self.assertEqual(list(fetch_coinbase("BTC-USD",day,end,end+3600,request=cb)),[105.])
        self.assertEqual(list(fetch_kraken("BTC-USD",day,end,end+3600,request=kr)),[105.1])
        self.assertTrue(fetch_coinbase("BTC-USD",day,end,end-1,request=cb).empty)
        # Kraken's final row is never a completed mark, even if its timestamp is old.
        krrows.pop()
        self.assertTrue(fetch_kraken("BTC-USD",day,end,end+3600,request=kr).empty)
        with self.assertRaisesRegex(ValueError,"COINBASE_IDENTITY"):
            fetch_coinbase("BTC-USD",day,end,end+3600,request=lambda *a:{"id":"BTC-USD","base_currency":"BTC","quote_currency":"USDT"})
        with self.assertRaisesRegex(ValueError,"KRAKEN_IDENTITY"):
            fetch_kraken("BTC-USD",day,end,end+3600,request=lambda *a:{"error":[],"result":{"XXBTZUSD":{"altname":"XBTUSD","base":"XXBT","quote":"USDT"}}})
        cbrows[0][0]=day+1
        with self.assertRaisesRegex(ValueError,"UTC_BUCKET_INVALID"):
            fetch_coinbase("BTC-USD",day,end,end+3600,request=cb)
    def test_crypto_recovery_policy_and_fail_closed(self):
        from nav_crypto_recovery_v2410 import recover_crypto
        from nav_capture_recovery_v246 import recover_exact
        expected=pd.Timestamp("2026-07-17")
        dates=pd.date_range("2026-07-03","2026-07-16")
        p=pd.Series(100.,index=dates)
        cb=pd.concat([p,pd.Series([105.],index=[expected])])
        kr=cb*1.001
        clock=lambda:pd.Timestamp("2026-07-18T03:00:00Z")
        cbf=lambda *a:cb
        krf=lambda *a:kr
        proof,audit=recover_crypto("BTC-USD",p,expected,coinbase=cbf,kraken=krf,clock=clock)
        self.assertEqual(audit["status"],"RECOVERED")
        self.assertEqual(proof["coinbase_close"],105.)
        self.assertEqual(proof["overlap_count"],14)
        self.assertLess(proof["target_gap"],.005)
        for symbol,primary,c,k,now,reason in [
            ("BTC-USD",p,cb,kr*1.02,clock,"CROSS_VENUE_GAP"),
            ("BTC-USD",p,cb*1.03,kr*1.03,clock,"REFERENCE_GAP"),
            ("BTC-USD",p.iloc[-4:],cb,kr,clock,"OVERLAP_INSUFFICIENT"),
            ("BTC-USD",p,cb.iloc[:-1],kr,clock,"EXACT_SESSION_MISSING"),
            ("BTC-USD",p,cb,kr,lambda:pd.Timestamp("2026-07-17T23:59:59Z"),"UTC_DAY_INCOMPLETE"),
            ("BTC-USDT",p,cb,kr,clock,"UNSUPPORTED_IDENTITY"),
        ]:
            proof,audit=recover_crypto(symbol,primary,expected,coinbase=lambda *a:c,kraken=lambda *a:k,clock=now)
            self.assertIsNone(proof)
            self.assertEqual(audit["reason"],reason)
        meta={"price":p,"instrument_id":"BTC-USD","currency":"USD","source":"fixture","splits":[],"split_ratios":{},"foreign":True,"calendar":None}
        result,audit=recover_exact("BTC-USD","加密貨幣",meta,expected,dates[0],chart=lambda *a,**kw:(p,{},"USD"),coinbase=cbf,kraken=krf,clock=clock)
        self.assertEqual(audit["status"],"RECOVERED")
        self.assertEqual(result["price"].loc[expected],105.)
        self.assertNotIn(expected,meta["price"].index)
        result,audit=recover_exact("BTC-USD","加密貨幣",meta,expected,dates[0],chart=lambda *a,**kw:(p,{},"USDT"),coinbase=cbf,kraken=krf,clock=clock)
        self.assertEqual(audit["status"],"UNRECOVERED")
        self.assertNotIn(expected,result["price"].index)
    def test_crypto_recovery_full_nav_and_receipt_validation(self):
        from nav_capture_recovery_v246 import recover_exact
        expected=pd.Timestamp("2026-07-17")
        dates=pd.date_range("2026-07-03","2026-07-16")
        p=pd.Series(100.,index=dates)
        cb=pd.concat([p,pd.Series([105.],index=[expected])])
        kr=cb*1.001
        now=datetime.fromisoformat("2026-07-18T10:15:00+08:00")
        row=deepcopy(self.row)
        row["ledger_data"][1].update(ticker="BTC-USD",category="加密貨幣",shares=.1)
        meta={"price":p,"instrument_id":"BTC-USD","currency":"USD","source":"fixture","splits":[],"split_ratios":{},"foreign":True,"calendar":None,"bucket":"crypto"}
        recovered,audit=recover_exact("BTC-USD","加密貨幣",meta,expected,dates[0],chart=lambda *a,**kw:(p,{},"USD"),coinbase=lambda *a:cb,kraken=lambda *a:kr,clock=lambda:pd.Timestamp(now))
        market={"assets":{"BTC-USD":recovered},"fx":pd.Series([32.],index=[expected])}
        record=make_snapshot(row,now,market)
        _,tx,_=parse_inputs(row)
        self.assertTrue(validate_snapshot(record,tx)["quote_dates_verified"])
        self.assertEqual(record["assets"],836)
        self.assertEqual(record["valuation"]["holdings"][0]["native_price"],105.)
        broken=deepcopy(record)
        broken["valuation"]["holdings"][0]["quote_recovery"]["kraken_close"]=150.
        with self.assertRaisesRegex(ValueError,"Crypto target close conflict"):validate_snapshot(broken,tx)
        broken=deepcopy(record)
        del broken["valuation"]["holdings"][0]["quote_recovery"]
        with self.assertRaisesRegex(ValueError,"Crypto recovery receipt missing"):validate_snapshot(broken,tx)
    def test_private_diagnostic_redaction(self):
        import capture_private_nav as nav
        from unittest.mock import Mock
        client=Mock()
        issue=CoverageIssue("MISSING_SESSION_PRICE","PRIVATE_TICKER",pd.Timestamp("2026-07-17"),"private token",expected_session="2026-07-17",source="private url")
        with patch.object(nav,"CAPTURE_CLIENT",client),patch.object(nav,"CAPTURE_DATE","2026-07-18"),patch.dict("os.environ",{"GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1"}):
            nav.store_private_diagnostic("MISSING_SESSION_PRICE",issue)
        client.table.assert_called_once_with("nav_capture_diagnostics_v246")
        record=client.table.return_value.insert.call_args.args[0]
        self.assertEqual(record["details"]["first_blocker"]["ticker"],"PRIVATE_TICKER")
        self.assertNotIn("private token",str(record))
        self.assertNotIn("private url",str(record))
    def test_negative_cash_and_ledger_fingerprint(self):
        record=self.snapshot()
        self.row["ledger_data"][0]["totalCashFlow"]=999
        _,tx,_=parse_inputs(self.row)
        with self.assertRaisesRegex(ValueError,"fingerprint"):validate_snapshot(record,tx)
        self.row["ledger_data"][0]["totalCashFlow"]=400
        with self.assertRaisesRegex(CaptureBlocked,"NEGATIVE_CASH"):self.snapshot()
    def test_capture_pair_failure_survives_bridge_warning(self):
        a, b = pd.to_datetime(["2026-07-11", "2026-07-18"])
        history = [{"date": str(d.date())} for d in (a, b)]
        mode = "automated_completed_daily_marks"
        records = [{"date": r["date"], "captured_at": "", "fallback_count": 0, "capture_mode": mode,
                    "quote_dates_verified": True, "cutoff_date": None, "fx_quote_date": None} for r in history]
        failure = {"start": records[0]["date"], "end": records[1]["date"],
                   "status": "FAILED", "cash_bridge_twd": 5., "rounding_bridge_twd": 0.}
        with patch("performance_pit_nav.validate_snapshot", side_effect=records), \
             patch("performance_pit_nav.pair", return_value=failure):
            result, _ = build_pit(history, [], {a: 100., b: 100.}, {})
        self.assertEqual(result["adjacent_pairs"][0]["status"], "FAILED")
        self.assertEqual(result["adjacent_pair_count"], 0)

    def test_two_auto_snapshots_and_benchmark(self):
        record=self.snapshot()
        now2=datetime.fromisoformat("2026-07-18T10:15:00+08:00")
        self.market["assets"]["X"]["price"]=pd.concat([self.p,pd.Series([120.],index=pd.to_datetime(["2026-07-17"]))])
        self.market["fx"]=pd.Series([32.,32.],index=pd.to_datetime(["2026-07-09","2026-07-17"]))
        r2=make_snapshot(self.row,now2,self.market)
        _,tx,_=parse_inputs(self.row)
        nav={pd.Timestamp(r["date"]):r["assets"] for r in (record,r2)}
        out,valid=build_pit([record,r2],tx,nav,{"1W":{"start":record["date"],"end":r2["date"]}})
        self.assertEqual(out["pair_count"],1)
        self.assertAlmostEqual(out["windows"]["1W"]["asset_pnl_twd"],50.)
        cfg={"weights":{"taiwan_equity":.6,"cash":.4},"currency":{"taiwan_equity":"TWD","cash":"USD"},"proxies":{"taiwan_equity":"0050.TW","cash":"BOXX"}}
        bprices={"taiwan_equity":self.market["assets"]["X"]["price"],"cash":pd.Series([1.,1.],index=pd.to_datetime(["2026-07-10","2026-07-17"]))}
        bf=build_brinson(valid,tx,nav,cfg,(bprices,self.market["fx"]))
        self.assertEqual(bf["status"],"OK_RESEARCH_ONLY",bf)
        self.assertAlmostEqual(bf["latest"]["identity_error_pp"],0.)

if __name__=="__main__":unittest.main()

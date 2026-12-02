import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_panel import build_panel,validate_panel,pit_training_rows,archived_capture_view,COLUMNS
from econometrics_diagnostics import diagnose_series,last_contiguous,build_diagnostics
from econometrics_report import build_report,validate_report

class EconometricsPanelTests(unittest.TestCase):
    def fixture(self):
        dates=pd.date_range("2026-01-03",periods=15,freq="W-SAT")
        friday=dates-pd.Timedelta(days=1)
        nav={d:1000.+i for i,d in enumerate(dates)}
        market={"assets":{"B":{"instrument_id":"BTC-USD","currency":"USD","foreign":True,"bucket":"crypto",
                            "calendar":None,"splits":[],"price":pd.Series(np.arange(100.,115.),index=friday),"source":"synthetic"}},
                "fx":pd.Series(np.arange(30.,31.5,.1)[:15],index=friday)}
        tx=[{"date":dates[2],"type":"buy","ticker":"B","qty":1.,"flow":-100.,"category":"加密貨幣"}]
        d=dates[-1];stamp=(d.tz_localize("Asia/Taipei")+pd.Timedelta(hours=11)).isoformat()
        captured={str(d.date()):{"capture_mode":"automated_completed_daily_marks","quote_dates_verified":True,"captured_at":stamp,
                   "cutoff_date":str(friday[-1].date()),"nav":1000.,"holdings":{"B":{"market_value_twd":100.,"instrument_id":"BTC-USD",
                   "currency":"USD","native_price":3.,"fx_to_twd":33.333333333,"quote_as_of":str(friday[-1].date()),"price_provider":"recorded source"}}}}
        cfg={"illustrative_policy":{"proxies":{"crypto":"BTC-USD"},"currency":{"crypto":"USD"}}}
        bmarket=({"crypto":market["assets"]["B"]["price"].copy()},market["fx"])
        return dates,nav,market,tx,captured,cfg,bmarket
    def make(self,fixture=None):
        dates,nav,market,tx,captured,cfg,bmarket=fixture or self.fixture()
        return build_panel(nav,tx,tx,market,bmarket,cfg,captured,weeks=14,observed_at=(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC"))
    def asset_rows(self,p):return [dict(zip(COLUMNS,r)) for r in p["rows"] if r[0]=="asset:BTC-USD:USD"]
    def test_panel_pit_and_universe(self):
        p=self.make();r=self.asset_rows(p)
        self.assertEqual(len(r),15)
        self.assertIsNone(r[0]["local_price_return"])
        self.assertIsNone(r[2]["ledger_held_before_signal"]) # same-day trade is not available
        self.assertTrue(r[3]["ledger_held_before_signal"])
        self.assertTrue(all(x["historical_universe_eligible"] is None and x["market_available_at"] is None for x in r))
        self.assertEqual(pit_training_rows(p,p["observed_at"]),[])
        self.assertEqual(len(archived_capture_view(p,p["observed_at"])),1)
        self.assertEqual(archived_capture_view(p,r[-2]["decision_at"]),[])
        self.assertAlmostEqual(r[-1]["historical_weight"],.1)
        self.assertIsNone(r[-2]["historical_weight"])
        self.assertEqual(r[-1]["captured_native_price"],3.)
        self.assertAlmostEqual(r[1]["twd_price_return"],101*30.1/(100*30)-1)
        self.assertAlmostEqual(r[4]["momentum_1m"],104*30.4/(100*30)-1)
        self.assertIsNone(r[3]["momentum_1m"])
        self.assertIsNone(r[-1]["market_beta_52w"])
        self.assertTrue(validate_panel(p))
        self.assertEqual(len(p["coverage"]["balanced_total_return_dates"]),14)
    def test_missing_and_future_quotes_no_fill(self):
        f=self.fixture();dates,nav,market,tx,captured,cfg,bmarket=f
        series=market["assets"]["B"]["price"]
        market["assets"]["B"]["price"]=series.drop(series.index[5])
        r=self.asset_rows(self.make(f))
        self.assertIsNone(r[5]["raw_price"])
        self.assertIsNone(r[6]["twd_price_return"])
        self.assertIsNone(r[8]["momentum_1m"])
        self.assertIsNotNone(r[10]["momentum_1m"])
        before=self.asset_rows(self.make())
        f=self.fixture();s=f[2]["assets"]["B"]["price"]
        f[2]["assets"]["B"]["price"]=pd.concat([s,pd.Series([99999.],index=[f[0][-1]+pd.Timedelta(days=2)])])
        self.assertEqual(before,self.asset_rows(self.make(f)))
    def test_duplicate_quote_asset_key_and_forged_availability(self):
        f=self.fixture();m=f[2]["assets"]["B"];s=m["price"];m["price"]=pd.concat([s,s.iloc[-1:]])
        r=self.asset_rows(self.make(f))
        self.assertTrue(all(x["raw_price"] is None for x in r))
        self.assertTrue(any("DUPLICATE" in x["reason"] for x in r))
        f=self.fixture();f[2]["assets"]["ALIAS"]=dict(f[2]["assets"]["B"])
        p=self.make(f)
        self.assertEqual(sum(a["identity_status"]=="IDENTITY_UNVERIFIED_OR_DUPLICATE" for a in p["assets"]),2)
        p=self.make()
        broken=copy.deepcopy(p);broken["rows"].append(broken["rows"][0])
        with self.assertRaises(ValueError):validate_panel(broken)
        broken=copy.deepcopy(p);broken["rows"][0][COLUMNS.index("market_available_at")]=broken["rows"][0][2]
        with self.assertRaises(ValueError):validate_panel(broken)
        broken=copy.deepcopy(p);broken["rows"][0][COLUMNS.index("historical_universe_eligible")]=True
        with self.assertRaises(ValueError):validate_panel(broken)
        broken=copy.deepcopy(p);broken["rows"][0][COLUMNS.index("price_date")]="2099-01-01"
        with self.assertRaises(ValueError):validate_panel(broken)
    def test_report_contract_serialization_and_no_promotion(self):
        dates,nav,market,tx,captured,cfg,bmarket=self.fixture()
        r=build_report(nav,tx,tx,market,bmarket,cfg,captured,weeks=14,observed_at=(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC"))
        self.assertTrue(validate_report(r))
        json.dumps(r,allow_nan=False)
        self.assertEqual(r["phases"]["1.2"],"NOT_IMPLEMENTED")
        self.assertTrue(all(x["status"]=="INSUFFICIENT_DATA" for x in r["diagnostics"]["series"]))
        r["production_optimizer_enabled"]=True
        with self.assertRaises(ValueError):validate_report(r)

class EconometricsDiagnosticsTests(unittest.TestCase):
    def test_stationary_ar_white_noise_and_random_walk(self):
        rng=np.random.default_rng(7241);n=700
        eps=rng.normal(size=n);ar=np.zeros(n)
        for i in range(1,n):ar[i]=.75*ar[i-1]+eps[i]
        a=diagnose_series(ar,is_return=True)
        self.assertEqual(a["stationarity"][0]["assessment"],"CONSISTENT_WITH_SPECIFIED_STATIONARITY")
        self.assertIn(1,a["dependence"]["positive_autocorrelation_lags"])
        self.assertTrue(a["dependence"]["serial_dependence_detected"])
        w=diagnose_series(np.random.default_rng(911).normal(size=n),is_return=True)
        self.assertEqual(w["stationarity"][0]["status"],"RESEARCH_ONLY")
        self.assertFalse(w["dependence"]["serial_dependence_detected"])
        rw=np.cumsum(np.random.default_rng(184).normal(size=n))+.05*np.arange(n)
        r=diagnose_series(rw,is_return=False)
        self.assertEqual(len(r["stationarity"]),2)
        self.assertEqual(r["stationarity"][0]["status"],"NON_STATIONARY")
        self.assertIsNone(r["dependence"])
    def test_garch_generated_returns_arch_lm(self):
        rng=np.random.default_rng(71);n=1500;z=rng.normal(size=n);r=np.zeros(n);v=np.ones(n)
        for i in range(1,n):
            v[i]=.1+.2*r[i-1]**2+.7*v[i-1];r[i]=np.sqrt(v[i])*z[i]
        d=diagnose_series(r[200:],is_return=True)
        self.assertTrue(d["dependence"]["conditional_heteroskedasticity_detected"])
        self.assertTrue(all(x["p_value_holm"]>=x["p_value"] for x in d["dependence"]["arch_lm"]))
    def test_missing_blocks_short_and_constant(self):
        rr=[{"timestamp":str(d.date()),"x":v} for d,v in zip(pd.date_range("2026-01-03",periods=6,freq="W-SAT"),[1.,2.,None,3.,4.,None])]
        x,s=last_contiguous(rr,"x")
        np.testing.assert_array_equal(x,[3.,4.])
        self.assertEqual(s["trailing_missing"],1)
        self.assertEqual(diagnose_series(x,is_return=True)["status"],"INSUFFICIENT_DATA")
        self.assertEqual(diagnose_series(np.ones(100),is_return=True)["status"],"DIAGNOSTIC_FAILED")
        with patch("econometrics_diagnostics.adfuller",side_effect=ValueError("synthetic failure")):
            r=diagnose_series(np.random.default_rng(1).normal(size=80),is_return=True)
        self.assertEqual(r["status"],"PARTIAL")
        self.assertEqual(r["stationarity"][0]["status"],"DIAGNOSTIC_FAILED")

if __name__=="__main__":unittest.main()

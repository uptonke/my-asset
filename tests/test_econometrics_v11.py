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
from econometrics_extensions import align_benchmark_history,panel_cohorts,cross_asset_summary
from econometrics_vintage_archive import archive_payload,canonical,as_of_vintage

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
    def test_whole_benchmark_reuse_and_conflict(self):
        dates,nav,market,tx,captured,cfg,bmarket=self.fixture()
        idx=pd.date_range("2025-01-01",periods=60)
        full=pd.Series(np.linspace(100.,150.,60),index=idx)
        market["assets"]["B"]["price"]=full
        base=full.iloc[-30:].copy()*2
        prices={"crypto":base}
        aligned,audit=align_benchmark_history(market,(prices,market["fx"]),cfg)
        self.assertEqual(audit["rows"][0]["status"],"REUSED_FULL_ASSET_SERIES")
        self.assertIs(aligned[0]["crypto"],full)
        self.assertIs(prices["crypto"],base)
        conflict=base.copy();conflict.iloc[0]*=1.02
        aligned,audit=align_benchmark_history(market,({"crypto":conflict},market["fx"]),cfg)
        self.assertEqual(audit["rows"][0]["reason"],"OVERLAP_RETURN_BASIS_CONFLICT")
        self.assertIs(aligned[0]["crypto"],conflict)
        missing=full.drop(full.index[-3]);market["assets"]["B"]["price"]=missing
        aligned,audit=align_benchmark_history(market,(prices,market["fx"]),cfg)
        self.assertEqual(audit["rows"][0]["reason"],"CANDIDATE_LOSES_SHARED_SESSIONS")
    def test_cohorts_and_archive_no_lookahead(self):
        p=self.make()
        out={r["cohort"]:r for r in panel_cohorts(p)["cohorts"]}
        self.assertEqual(len(out["full_unbalanced"]["fixed_balanced_dates"]),14)
        self.assertEqual(out["crypto"]["latest_valid"],1)
        self.assertEqual(out["long_history"]["latest_members"],0)
        self.assertIsNone(out["historical_ledger"]["fixed_balanced_dates"])
        self.assertEqual(out["certified_pit"]["valid_observations"],0)
        self.assertGreater(out["historical_ledger"]["weekly_coverage"][0]["unknown_membership"],0)
        payload,digest=archive_payload(p)
        self.assertNotIn("historical_weight",payload["columns"])
        self.assertNotIn("ledger_held_before_signal",payload["columns"])
        self.assertTrue(all(a["kind"]!="portfolio" for a in payload["assets"]))
        stamp=pd.Timestamp(payload["observed_at"])+pd.Timedelta(minutes=2)
        rec={"observed_at":payload["observed_at"],"recorded_at":stamp.isoformat(),"payload_sha256":digest,"payload":canonical(payload).decode("utf-8")}
        self.assertIsNone(as_of_vintage([rec],payload["observed_at"]))
        self.assertIs(as_of_vintage([rec],stamp),rec)
        corrupted=dict(rec,payload_sha256="0"*64)
        with self.assertRaises(ValueError):as_of_vintage([corrupted],stamp)

    def test_pit_evidence_audit_temporal_and_integrity_gates(self):
        from econometrics_pit_audit import audit_records,validate_audit,blank,read_audit
        p=self.make()
        dates,nav,market,tx,captured,cfg,bmarket=self.fixture()
        old=build_panel({d:v for d,v in nav.items() if d<dates[-1]},tx,tx,market,bmarket,cfg,{},weeks=13,
                       observed_at=(dates[-2]+pd.Timedelta(days=2)).tz_localize("UTC"))
        def record(panel):
            payload,digest=archive_payload(panel)
            stamp=pd.Timestamp(payload["observed_at"])+pd.Timedelta(minutes=2)
            wk=str((stamp-pd.Timedelta(days=stamp.weekday())).date())
            return {"vintage_week":wk,"observed_at":payload["observed_at"],"recorded_at":stamp.isoformat(),
                    "payload_sha256":digest,"payload":canonical(payload).decode("utf-8")}
        earlier,later=record(old),record(p)
        result=audit_records(p,[earlier,later])
        self.assertTrue(validate_audit(result,p))
        self.assertEqual(result["status"],"PARTIAL")
        self.assertEqual(result["historical_pit_training_rows"],0)
        self.assertFalse(result["historical_universe_certified"])
        self.assertEqual(result["rows"][-2]["status"],"NO_ASOF_ARCHIVE")
        last=result["rows"][-1]
        self.assertEqual(last["status"],"ARCHIVE_VERIFIED")
        self.assertEqual(last["archive"]["payload_sha256"],earlier["payload_sha256"])
        self.assertEqual(last["grid_age_days"],7)
        self.assertEqual(last["exact_mark_rows"],0)
        self.assertEqual(last["captured_price_rows"],1)
        self.assertEqual(last["captured_weight_rows"],1)
        self.assertEqual(audit_records(p,[later])["rows"][-1]["status"],"NO_ASOF_ARCHIVE")
        with self.assertRaises(ValueError):audit_records(p,[dict(earlier,payload_sha256="0"*64)])
        forged=copy.deepcopy(result);forged["rows"][-1]["archive"]={k:later[k] for k in ("vintage_week","recorded_at","observed_at","payload_sha256")}
        with self.assertRaises(ValueError):validate_audit(forged,p)
        forged=copy.deepcopy(result);forged["historical_universe_certified"]=True
        with self.assertRaises(ValueError):validate_audit(forged,p)
        forged=copy.deepcopy(result);forged["rows"][-1]["captured_price_rows"]+=1
        with self.assertRaises(ValueError):validate_audit(forged,p)
        self.assertTrue(validate_audit(blank(p),p))
        # Missing archive table/read failure stays explicit; no fallback.
        from unittest.mock import MagicMock
        client=MagicMock();client.table.side_effect=RuntimeError("archive inaccessible")
        failed=read_audit(p,client)
        self.assertEqual(failed["audit_status"],"AUDIT_FAILED")
        self.assertTrue(validate_audit(failed,p))
        self.assertTrue(all(r["archive"] is None for r in failed["rows"]))

    def test_cross_summary_duplicate_and_adjusted_pvalues(self):
        p=self.make()
        rows=[]
        for a in p["assets"]:
            kind=a["kind"]
            label="recorded_dietz_simple_return" if kind=="portfolio" else "fx_simple_return" if kind=="fx" else "twd_total_simple_return_proxy"
            rows.append({"asset_id":a["asset_id"],"series":label,"sample_size":80,"status":"RESEARCH_ONLY",
                         "dependence":{"status":"RESEARCH_ONLY","acf":[{"lag":1,"coefficient":.2,"p_value":.02}],
                         "ljung_box":[{"lag":4,"p_value":.03}],"arch_lm":[{"lag":4,"p_value":.01}]}})
        summary=cross_asset_summary(p,{"series":rows})
        self.assertEqual(summary["family_counts"]["acf1"],3)
        dup=next(r for r in summary["rows"] if r["kind"]=="benchmark")
        self.assertTrue(dup["duplicate_identity"])
        self.assertIsNone(dup["acf1_holm"])
        self.assertAlmostEqual(next(r for r in summary["rows"] if r["kind"]=="asset")["acf1_holm"],.06)
    def test_report_contract_serialization_and_no_promotion(self):
        dates,nav,market,tx,captured,cfg,bmarket=self.fixture()
        r=build_report(nav,tx,tx,market,bmarket,cfg,captured,weeks=14,observed_at=(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC"))
        self.assertTrue(validate_report(r))
        json.dumps(r,allow_nan=False)
        self.assertEqual(r["phases"]["1.0.4"],"PARTIAL")
        self.assertEqual(r["pit_evidence_audit"]["audit_status"],"NOT_ATTEMPTED")
        self.assertEqual(r["phases"]["1.2"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.2.1"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.2.2"],"INSUFFICIENT_DATA")
        self.assertEqual(r["diagnostics"]["revision"],"1.1.2")
        self.assertFalse(r["time_series_models"]["forecast_permission"])
        self.assertEqual(r["phases"]["1.3"],"INSUFFICIENT_DATA")
        for phase in ("1.3.5","1.3.6","1.3.7"):
            self.assertEqual(r["phases"][phase],"INSUFFICIENT_DATA")
        forged=copy.deepcopy(r)
        forged["advanced_volatility"]["forecast_permission"]=True
        with self.assertRaises(ValueError):validate_report(forged)
        self.assertEqual(r["phases"]["1.3.3"],"RESEARCH_ONLY")
        self.assertEqual(r["phases"]["1.4"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.3.4"],"RESEARCH_ONLY")
        self.assertEqual(r["phases"]["1.4.4"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.5"],"PARTIAL")
        self.assertEqual(r["phases"]["1.5.1"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.5.2"],"INSUFFICIENT_DATA")
        self.assertEqual(r["phases"]["1.5.3"],"INSUFFICIENT_DATA")
        for phase in ("1.4.1","1.4.2","1.4.3"):
            self.assertEqual(r["phases"][phase],"INSUFFICIENT_DATA")
        forged=copy.deepcopy(r)
        forged["panel_regression"]["sample"]["observations"]+=1
        with self.assertRaises(ValueError):validate_report(forged)
        forged=copy.deepcopy(r)
        forged["model_validation_dashboard"]["forecast_permission"]=True
        with self.assertRaises(ValueError):validate_report(forged)
        self.assertFalse(r["volatility_models"]["forecast_permission"])
        forged=copy.deepcopy(r)
        forged["volatility_models"]["rows"][0]["sample_size"]+=1
        with self.assertRaises(ValueError):validate_report(forged)
        self.assertTrue(all(x["status"]=="INSUFFICIENT_DATA" for x in r["diagnostics"]["series"]))
        forged=copy.deepcopy(r)
        forged["time_series_models"]["rows"][0]["sample_size"]+=1
        with self.assertRaises(ValueError):validate_report(forged)
        forged=copy.deepcopy(r)
        forged["time_series_models"]["forecast_permission"]=True
        with self.assertRaises(ValueError):validate_report(forged)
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
        rw=np.cumsum(np.random.default_rng(1).normal(size=n))+.05*np.arange(n)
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



class EconometricsModelTests(unittest.TestCase):
    def test_chronological_fixed_comparison_and_failure(self):
        from econometrics_models import evaluate, ORDERS, NAMES
        dates=[str(d.date()) for d in pd.date_range("2024-01-06",periods=65,freq="W-SAT")]
        x=np.random.default_rng(44).normal(0,.02,len(dates))
        seen=[]
        def fake(train,name):
            seen.append((len(train),name,train.copy()))
            if name=="MA_1" and len(train)==59:raise ValueError("synthetic nonconvergence")
            return float(train.mean()),{"converged":True}
        with patch("econometrics_models.fit_candidate",side_effect=fake):
            result=evaluate(x,dates)
        self.assertEqual([r["name"] for r in result["candidates"]],list(NAMES))
        self.assertEqual(len(seen),8*len(ORDERS))
        for n,_,train in seen:np.testing.assert_array_equal(train,x[:n])
        self.assertEqual(result["folds"][0]["train_end"],dates[-9])
        self.assertEqual(result["folds"][0]["target_date"],dates[-8])
        ma=next(r for r in result["candidates"] if r["name"]=="MA_1")
        self.assertIsNone(ma["metrics"])
        self.assertEqual(len(ma["failures"]),1)
        self.assertEqual(len(ma["errors_pp"]),8)
        self.assertEqual(evaluate(x[:59],dates[:59])["status"],"INSUFFICIENT_DATA")
        with self.assertRaises(ValueError):evaluate(x[:-1],dates[:30]+dates[31:])
        json.dumps(result,allow_nan=False)

    def test_real_ar_fit_and_integrated_transform(self):
        from econometrics_models import fit_candidate
        rng=np.random.default_rng(100);x=np.zeros(120)
        for i in range(1,len(x)):x[i]=.55*x[i-1]+rng.normal(0,.015)
        for name in ("AR_1","MA_1","ARMA_1_1","ARIMA_1_1_1"):
            pred,diag=fit_candidate(x,name)
            self.assertTrue(np.isfinite(pred))
            self.assertTrue(diag["converged"])
            self.assertTrue(all(np.isfinite(v) for v in diag["parameters"].values()))
            json.dumps(diag,allow_nan=False)
        self.assertEqual(diag["order"],[1,1,1])
        self.assertEqual(diag["trend"],"n")


class EconometricsVolatilityTests(unittest.TestCase):
    def test_same_origins_and_loss_metrics(self):
        from econometrics_volatility import evaluate, SPECS, NAMES, metrics, baseline
        dates=[str(d.date()) for d in pd.date_range("2023-01-07",periods=115,freq="W-SAT")]
        x=np.random.default_rng(14).normal(0,.025,len(dates));seen=[]
        def fake(train,name):
            seen.append((len(train),name,train.copy()))
            if name=="EGARCH_T" and len(train)==108:raise ValueError("synthetic nonconvergence")
            return baseline(train,"HISTORICAL_26"),{"converged":True}
        with patch("econometrics_volatility.fit_candidate",side_effect=fake):
            out=evaluate(x,dates)
        self.assertEqual([c["name"] for c in out["candidates"]],list(NAMES))
        self.assertEqual(len(seen),8*len(SPECS))
        for n,_,train in seen:np.testing.assert_array_equal(train,x[:n]*100)
        self.assertEqual(out["folds"][0]["train_end"],dates[-9])
        self.assertEqual(out["folds"][0]["target_date"],dates[-8])
        self.assertEqual(out["candidates"][2]["qlike_improvement_vs_historical"],0)
        self.assertEqual(out["candidates"][2]["last_historical_vol_ratio"],1)
        self.assertIsNone(out["candidates"][-1]["metrics"])
        self.assertIsNone(out["candidates"][-1]["last_historical_risk_band"])
        self.assertEqual(evaluate(x[:111],dates[:111])["status"],"INSUFFICIENT_DATA")
        self.assertIsNone(metrics([0.]*8,[0.]*8))
        self.assertAlmostEqual(metrics([1.]*8,[1.]*8)["qlike"],1.)
        with self.assertRaises(ValueError):evaluate(x[:-1],dates[:30]+dates[31:])
        json.dumps(out,allow_nan=False)

    def test_persistence_and_real_garch(self):
        from econometrics_volatility import fit_candidate,parameter_persistence
        self.assertAlmostEqual(parameter_persistence({"omega":.1,"alpha[1]":.1,"beta[1]":.8},"GARCH_NORMAL"),.9)
        with self.assertRaises(ValueError):parameter_persistence({"omega":.1,"alpha[1]":.2,"beta[1]":.9},"GARCH_NORMAL")
        with self.assertRaises(ValueError):parameter_persistence({"omega":.1,"alpha[1]":.1,"beta[1]":.8,"nu":2.},"GARCH_T")
        rng=np.random.default_rng(441);z=rng.normal(size=1500);v=np.ones(len(z));x=np.zeros(len(z))
        for i in range(1,len(z)):
            v[i]=.1+.12*x[i-1]**2+.75*v[i-1];x[i]=np.sqrt(v[i])*z[i]
        prediction,diag=fit_candidate(x[200:],"GARCH_NORMAL")
        self.assertGreater(prediction,0)
        self.assertTrue(diag["converged"])
        self.assertLess(diag["persistence"],1)
        json.dumps(diag,allow_nan=False)


class EconometricsLongReportTests(unittest.TestCase):
    def test_long_report_json_roundtrip(self):
        from build_performance_attribution import clean_json
        dates=pd.date_range("2023-01-07",periods=130,freq="W-SAT")
        friday=dates-pd.Timedelta(days=1)
        rng=np.random.default_rng(720)
        nav={d:float(v) for d,v in zip(dates,1000*np.cumprod(1+rng.normal(.002,.02,len(dates))))}
        price=pd.Series(100*np.cumprod(1+rng.normal(.001,.035,len(dates))),index=friday)
        fx=pd.Series(30*np.cumprod(1+rng.normal(0,.004,len(dates))),index=friday)
        market={"assets":{"B":{"instrument_id":"BTC-USD","currency":"USD","foreign":True,"bucket":"crypto",
                               "calendar":None,"splits":[],"price":price,"source":"synthetic"}},"fx":fx}
        tx=[{"date":dates[2],"type":"buy","ticker":"B","qty":1.,"flow":-100.,"category":"加密貨幣"}]
        cfg={"illustrative_policy":{"proxies":{"crypto":"BTC-USD"},"currency":{"crypto":"USD"}}}
        r=build_report(nav,tx,tx,market,({"crypto":price.copy()},fx),cfg,{},weeks=129,
                       observed_at=(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC"))
        self.assertTrue(any(row["folds"] for row in r["volatility_models"]["rows"]))
        serialized=json.loads(json.dumps(clean_json(r),allow_nan=False))
        self.assertTrue(validate_report(serialized))
        self.assertFalse(serialized["production_optimizer_enabled"])
        forged=copy.deepcopy(serialized)
        row=next(row for row in forged["volatility_models"]["rows"] if row["folds"])
        row["folds"][0]["realized_squared_return_pp2"]+=1
        with self.assertRaises(ValueError):validate_report(forged)
        forged=copy.deepcopy(serialized)
        row=next(row for row in forged["time_series_models"]["rows"] if row["folds"])
        row["candidates"][0]["metrics"]["bias_pp"]+=1
        with self.assertRaises(ValueError):validate_report(forged)
        forged=copy.deepcopy(serialized)
        row=next(row for row in forged["time_series_models"]["rows"] if row["folds"])
        row["candidates"][0]["forecasts"][0]["interval_95"]=[0.1,-0.1]
        with self.assertRaises(ValueError):validate_report(forged)
        forged=copy.deepcopy(serialized)
        row=next(row for row in forged["time_series_models"]["rows"] if row["folds"])
        row["folds"][0]["actual_return"]+=.01
        with self.assertRaises(ValueError):validate_report(forged)


class MatchedModelDashboardTests(unittest.TestCase):
    def test_common_and_pairwise_samples_are_not_mixed(self):
        from econometrics_validation_dashboard import compare_family
        dates=[str(d.date()) for d in pd.date_range("2026-01-03",periods=8,freq="W-SAT")]
        names=("ZERO","MEAN","AR")
        def row(id,losses,aligned=True):
            return {"asset_id":id,"ticker":id,"series":"simple","sample_size":80,"status":"RESEARCH_ONLY",
                    "folds":[{"target_date":d} for d in (dates if aligned else ["2025-01-04"]*8)],
                    "candidates":[{"name":name,"status":"RESEARCH_ONLY" if loss is not None else "INCOMPLETE",
                        "metrics":{"rmse_pp":loss} if loss is not None else None,
                        "failures":[] if loss is not None else [{"reason":"NOT_CONVERGED"}]}
                        for name,loss in zip(names,losses)]}
        f=compare_family({"rows":[row("A",[2,3,1]),row("B",[1,None,2]),row("STALE",[99,99,0],False)]},names,"rmse_pp",dates)
        group=f["comparisons"][0];ar=group["models"][2]
        self.assertEqual(group["common_asset_ids"],["A"])
        self.assertEqual(group["aligned_assets"],2)
        self.assertEqual(ar["common_mean_loss"],1)
        self.assertEqual(ar["pairwise_comparisons"][0]["assets"],2)
        self.assertEqual(ar["pairwise_comparisons"][0]["wins"],1)
        self.assertEqual(ar["pairwise_comparisons"][0]["losses"],1)
        self.assertEqual(ar["pairwise_comparisons"][0]["mean_loss_difference"],0)
        self.assertEqual(ar["pairwise_comparisons"][1]["assets"],1)
        self.assertEqual(f["coverage"][1]["explicit_nonconvergence_folds"],1)
        self.assertEqual(f["failure_rows"][0]["asset_id"],"B")

class PanelRegressionTests(unittest.TestCase):
    def test_aligned_sample_and_estimators(self):
        from econometrics_panel_regression import make_sample,fit_panel,FEATURES,MODELS
        rng=np.random.default_rng(317)
        dates=[str(d.date()) for d in pd.date_range("2023-01-07",periods=75,freq="W-SAT")]
        assets=[];rows=[];cross=[]
        for i in range(16):
            aid=f"asset:{i}"
            assets.append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":False})
            cross.append({"asset_id":aid,"duplicate_identity":i==15})
            x=rng.normal(size=(len(dates),3))
            y=np.r_[0.,x[:-1]@np.array([.01,-.006,.003])+rng.normal(0,.02,len(dates)-1)+rng.normal(0,.01)]
            for j,d in enumerate(dates):
                r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=d,twd_total_return_proxy=float(y[j]))
                r.update({k:float(x[j,kidx]) for kidx,k in enumerate(FEATURES)})
                if j==15 and i==0:r[FEATURES[0]]=None
                rows.append([r[k] for k in COLUMNS])
        panel={"assets":assets,"timestamps":dates,"rows":rows}
        frame,sample=make_sample(panel,{"rows":cross})
        self.assertEqual(sample["entities"],15)
        self.assertEqual(sample["dates"],74)
        self.assertEqual(sample["observations"],15*74-1)
        self.assertFalse(sample["balanced"])
        self.assertNotIn("asset:15",sample["entity_counts"])
        self.assertTrue(all((pd.Timestamp(d)-pd.Timestamp(t)).days==7 for (_,d),t in frame["feature_date"].items()))
        result,h=fit_panel(frame,sample)
        self.assertEqual([m["name"] for m in result],list(MODELS))
        for m in result:
            self.assertEqual(m["status"],"RESEARCH_ONLY",m)
            self.assertEqual(m["nobs"],sample["observations"])
            self.assertEqual([c["feature"] for c in m["coefficients"]],["const",*FEATURES])
            self.assertAlmostEqual(m["coefficients"][1]["coefficient"],.01,delta=.004)
        json.dumps([result,h],allow_nan=False)

    def test_hausman_refuses_indefinite_covariance(self):
        from econometrics_panel_regression import hausman,FEATURES
        from types import SimpleNamespace
        a=pd.Series([.1,.2,.3],index=FEATURES)
        cov=pd.DataFrame(np.eye(3),index=FEATURES,columns=FEATURES)
        fe=SimpleNamespace(params=a,cov=cov)
        re=SimpleNamespace(params=a*.5,cov=cov*2)
        self.assertEqual(hausman(fe,re)["status"],"SINGULAR_OR_INDEFINITE_COVARIANCE")
        valid=hausman(re,fe)
        self.assertEqual(valid["status"],"DESCRIPTIVE")
        self.assertFalse(valid["automatic_model_selection"])
        self.assertAlmostEqual(valid["statistic"],.035)


class ResearchExtensionTests(unittest.TestCase):
    def test_loss_sensitivity_and_fold_failures(self):
        from econometrics_research_extensions import model_outliers
        dates=[str(d.date()) for d in pd.date_range("2026-01-03",periods=8,freq="W-SAT")]
        def row(id,err):
            return {"asset_id":id,"ticker":id,"series":"twd","sample_size":80,"status":"RESEARCH_ONLY",
                    "folds":[{"target_date":d} for d in dates],
                    "candidates":[{"name":k,"status":"RESEARCH_ONLY","metrics":{"rmse_pp":v},
                                   "errors_pp":[v]*8,"failures":[]} for k,v in (("ZERO",2.),("HISTORICAL_MEAN",2.),("AR_1",err))]}
        a=model_outliers({"timestamps":dates,"assets":[],"rows":[]},
                         {"rows":[row("A",1.),row("B",5.),row("C",1.)]},{"rows":[]})
        g=next(g for g in a["loss_sensitivity"] if g["baseline"]=="ZERO")
        self.assertAlmostEqual(g["mean"],-1/3)
        self.assertEqual(g["median"],1.)
        self.assertEqual(g["worst_assets"][0]["ticker"],"B")
        self.assertEqual(g["worst_assets"][0]["worst_folds"][0]["loss_difference"],-21.)
        self.assertEqual(g["leave_one_out_max"],1.)
        self.assertEqual(g["leave_one_out_min"],-1.)
        json.dumps(a,allow_nan=False)

    def test_covariance_and_joint_test_gates(self):
        from econometrics_research_extensions import covariance_diagnostics,joint_means_test
        from types import SimpleNamespace
        self.assertEqual(covariance_diagnostics([[1,2],[2,1]])["status"],"INVALID_COVARIANCE")
        self.assertEqual(covariance_diagnostics([[1,0],[0,1]])["rank"],2)
        k=["mean_a","mean_b","mean_c"]
        x=SimpleNamespace(params=pd.Series([1.,2.,3.],index=k),
                          cov=pd.DataFrame(np.eye(3),index=k,columns=k))
        self.assertEqual(joint_means_test(x,k)["statistic"],14.)
        x.cov.iloc[0,0]=-1.
        self.assertEqual(joint_means_test(x,k)["status"],"SINGULAR_OR_INDEFINITE_COVARIANCE")

    def test_panel_extensions_real_estimators_and_matched_sample(self):
        from econometrics_research_extensions import panel_extensions,EXTENDED
        rng=np.random.default_rng(410)
        dates=[str(d.date()) for d in pd.date_range("2023-01-07",periods=65,freq="W-SAT")]
        assets=[];rows=[];cross=[]
        for i in range(16):
            aid=f"asset:{i}"
            assets.append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":False})
            cross.append({"asset_id":aid,"duplicate_identity":False})
            x=rng.normal(size=(len(dates),len(EXTENDED)))
            x[:,0]+=i/10
            y=np.r_[0.,x[:-1]@np.array([.01,-.005,.002,0.,.001])+i*.001+rng.normal(0,.025,len(dates)-1)]
            for j,d in enumerate(dates):
                r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=d,twd_total_return_proxy=float(y[j]))
                r.update({k:float(x[j,kidx]) for kidx,k in enumerate(EXTENDED)})
                if j==15 and i==0:r[EXTENDED[-1]]=None
                rows.append([r[k] for k in COLUMNS])
        c,m,s=panel_extensions({"assets":assets,"timestamps":dates,"rows":rows},{"rows":cross})
        self.assertEqual(c["sample"]["observations"],16*64)
        self.assertEqual(s["sample"]["observations"],16*64-1)
        self.assertEqual(c["status"],"RESEARCH_ONLY")
        self.assertIsNotNone(c["random_effects"])
        self.assertEqual(m["status"],"RESEARCH_ONLY")
        self.assertEqual(s["status"],"RESEARCH_ONLY")
        self.assertEqual(len(s["specifications"]),2)
        self.assertTrue(all(r["nobs"]==s["sample"]["observations"] for r in s["specifications"]))
        json.dumps([c,m,s],allow_nan=False)


class ExtendedWalkforwardTests(unittest.TestCase):
    def fixture(self):
        dates=[str(d.date()) for d in pd.date_range("2023-01-07",periods=140,freq="W-SAT")]
        values=.006+.015*np.sin(np.arange(len(dates))/4)
        rows=[]
        for d,y in zip(dates,values):
            r=dict.fromkeys(COLUMNS);r.update(asset_id="A",timestamp=d,twd_total_return_proxy=float(y))
            rows.append([r[k] for k in COLUMNS])
        return {"timestamps":dates,"rows":rows},{"rows":[{"asset_id":"A","ticker":"A","series":"twd_total_simple_return_proxy","duplicate_identity":False}]}

    def test_training_gap_target_independence_and_loss_reconciliation(self):
        from econometrics_walkforward import build_walkforward,validate_walkforward,build_loss_tests,training_at
        panel,cross=self.fixture()
        j=COLUMNS.index("twd_total_return_proxy")
        panel["rows"][-1][j]=None
        with patch("econometrics_walkforward.validate_panel"),patch("econometrics_walkforward.return_fit",side_effect=lambda x,n:(float(np.mean(x)),{})),patch("econometrics_walkforward.variance_fit",side_effect=lambda x,n:(float(np.mean(x*x)),{})):
            a=build_walkforward(panel,cross)
            self.assertTrue(validate_walkforward(a,panel,cross))
            changed=copy.deepcopy(panel);changed["rows"][-1][j]=.25
            b=build_walkforward(changed,cross)
        for r,s in zip(a["rows"],b["rows"]):
            self.assertEqual(r["folds"][:-1],s["folds"][:-1])
            self.assertEqual([f["value"] for f in r["folds"][-1]["forecasts"]],[f["value"] for f in s["folds"][-1]["forecasts"]])
            self.assertTrue(all(f["loss"] is None for f in r["folds"][-1]["forecasts"]))
            self.assertLess(r["folds"][-1]["train_end"],r["folds"][-1]["target_date"])
        self.assertEqual(build_loss_tests(a)["status"],"INSUFFICIENT_DATA")
        self.assertEqual(build_loss_tests(b)["status"],"RESEARCH_ONLY")
        tampered=copy.deepcopy(b);tampered["rows"][0]["folds"][0]["forecasts"][0]["value"]+=.01
        with self.assertRaises(ValueError):validate_walkforward(tampered,changed,cross)
        self.assertIsNone(training_at([.01]*100+[None]+[.01]*51,152,"EXPANDING",52))
        self.assertEqual(len(training_at([.01]*150,150,"ROLLING_104",52)[1]),104)
        json.dumps([a,b,build_loss_tests(b)],allow_nan=False)

    def test_hac_and_holm_pairwise_counts(self):
        from econometrics_walkforward import paired_hac
        self.assertEqual(paired_hac([1.]*26)["status"],"CONSTANT_DIFFERENTIAL")
        v=paired_hac([float(x) for x in np.sin(np.arange(26))+.2])
        self.assertEqual(v["status"],"DESCRIPTIVE")
        self.assertTrue(0<=v["p_value"]<=1)

    def test_economic_delay_cost_and_missing_mark(self):
        from econometrics_economic_validation import build_economic
        from econometrics_walkforward import SPECS
        dates=[str(d.date()) for d in pd.date_range("2026-01-03",periods=27,freq="W-SAT")]
        panel={"assets":[]};walk={"target_dates":dates[1:],"rows":[]}
        for i in range(10):
            aid=str(i);panel["assets"].append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":False})
            fs=[]
            for k in range(26):
                fs.append({"train_n":104+k,"train_end":dates[k],"actual":.001+i*.0001,
                    "forecasts":[{"name":name,"value":None if name=="GARCH_T" and i==0 else float(i+1)} for name in SPECS["VOLATILITY"]["names"]]})
            walk["rows"].append({"asset_id":aid,"series":"twd_total_simple_return_proxy","family":"VOLATILITY","window":"EXPANDING","folds":fs})
        out=build_economic(panel,walk)
        self.assertEqual(out["status"],"RESEARCH_ONLY")
        self.assertEqual(len(out["simulations"]),15)
        self.assertTrue(all(len(r["folds"])==25 for r in out["simulations"]))
        for r in out["simulations"]:
            for k,f in enumerate(r["folds"]):
                self.assertEqual((f["signal_date"],f["execution_date"],f["target_date"]),tuple(dates[k:k+3]))
                self.assertLessEqual(f["turnover"],.1000000001)
                self.assertAlmostEqual(f["net_return"],(1-f["cost_fraction"])*(1+f["gross_return"])-1)
                if r["cost_multiplier"]==0:self.assertEqual(f["cost_fraction"],0.)
        g=next(r for r in out["simulations"] if r["method"]=="GARCH_T_INVERSE_VOL" and r["cost_multiplier"]==1)
        self.assertEqual(g["metrics"]["fallback_asset_folds"],25)
        self.assertGreater(g["metrics"]["paid_cost_pct_initial_nav"],0)
        walk["rows"][0]["folds"][8]["actual"]=None
        bad=build_economic(panel,walk)
        self.assertEqual(bad["status"],"INCOMPLETE")
        self.assertEqual(bad["asset_ids"],out["asset_ids"])
        self.assertTrue(all(r["metrics"] is None for r in bad["simulations"]))
        json.dumps([out,bad],allow_nan=False)

    def test_mundlak_sensitivity_same_sample(self):
        from econometrics_mundlak_sensitivity import build_mundlak_sensitivity,validate_mundlak_sensitivity
        from econometrics_panel_regression import FEATURES
        rng=np.random.default_rng(881)
        dates=[str(d.date()) for d in pd.date_range("2023-01-07",periods=60,freq="W-SAT")]
        panel={"assets":[],"timestamps":dates,"rows":[]};cross={"rows":[]}
        for i in range(16):
            aid=str(i);panel["assets"].append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":False})
            cross["rows"].append({"asset_id":aid,"duplicate_identity":False})
            x=rng.normal(size=(60,3));x[:,0]+=i/4
            y=np.r_[0.,x[:-1]@np.array([.01,-.003,.002])+i*.001+rng.normal(0,.02,59)]
            for j,d in enumerate(dates):
                r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=d,twd_total_return_proxy=float(y[j]))
                r.update({k:float(x[j,l]) for l,k in enumerate(FEATURES)})
                panel["rows"].append([r[k] for k in COLUMNS])
        out=build_mundlak_sensitivity(panel,cross)
        self.assertEqual(out["status"],"RESEARCH_ONLY")
        self.assertEqual(len(out["methods"]),4)
        self.assertTrue(validate_mundlak_sensitivity(out,panel,cross))
        json.dumps(out,allow_nan=False)


class ExpandedEconometricsTests(unittest.TestCase):
    def test_configurable_lags_no_display_retesting(self):
        from econometrics_diagnostics import validate_lag_config
        x=np.random.default_rng(182).normal(size=150)
        d=diagnose_series(x,is_return=True,lags=[1,4,8,24])
        self.assertEqual(d["dependence"]["requested_lags"],[1,4,8,24])
        self.assertEqual([r["lag"] for r in d["dependence"]["acf"]],list(range(1,25)))
        self.assertEqual([r["lag"] for r in d["dependence"]["ljung_box"]],[1,4,8,24])
        self.assertEqual(diagnose_series(x[:60],is_return=True,lags=[1,4,8,24])["dependence"]["effective_lags"],[1,4,8])
        for bad in ([],[0],[25],[1.5],[True]):
            with self.assertRaises(ValueError):validate_lag_config(bad)

    def test_full_candidate_contract_and_interval_metrics(self):
        from econometrics_models import evaluate,ORDERS,BASELINES,extended_metrics,baseline_prediction
        self.assertEqual(set(ORDERS.values()),{(1,0,0),(2,0,0),(5,0,0),(0,0,1),(0,0,2),(0,0,5),(1,0,1),(2,0,1),(1,0,2),(0,1,0),(1,1,0),(1,1,1)})
        self.assertEqual(BASELINES,("ZERO","HISTORICAL_MEAN","RANDOM_WALK_DRIFT"))
        dates=[str(d.date()) for d in pd.date_range("2024-01-06",periods=65,freq="W-SAT")]
        x=np.random.default_rng(114).normal(.002,.02,len(dates))
        def fake(train,name):
            pred=float(np.mean(train))
            return pred,{"interval_95":None if name=="MA_5" else [pred-.1,pred+.1],
                         "parameters":{"a":float(len(train))},"converged":True}
        with patch("econometrics_models.fit_candidate",side_effect=fake):
            a=evaluate(x,dates)
            changed=x.copy();changed[-1]=.30
            b=evaluate(changed,dates)
        self.assertEqual(len(a["candidates"]),15)
        for r,s in zip(a["candidates"],b["candidates"]):
            self.assertEqual(r["forecasts"],s["forecasts"])
            self.assertEqual(r["errors_pp"][:-1],s["errors_pp"][:-1])
        drift=a["candidates"][2]
        self.assertAlmostEqual(drift["forecasts"][0]["prediction"],baseline_prediction(x[:-8],"RANDOM_WALK_DRIFT"))
        ar=next(c for c in a["candidates"] if c["name"]=="AR_1")
        self.assertEqual(ar["metrics"]["interval_valid_folds"],8)
        self.assertEqual(ar["metrics"]["interval_coverage_95"],1.)
        self.assertAlmostEqual(ar["metrics"]["interval_mean_width_pp"],20.)
        self.assertEqual(ar["parameter_stability"]["a"]["first"],57.)
        self.assertEqual(ar["parameter_stability"]["a"]["last"],64.)
        self.assertAlmostEqual(ar["metrics"]["bias_pp"],np.mean(ar["errors_pp"]))
        self.assertAlmostEqual(ar["metrics"]["oos_r2_vs_zero"],1-np.sum(np.square(ar["errors_pp"]))/np.sum(np.square(a["candidates"][0]["errors_pp"])))
        ma=next(c for c in a["candidates"] if c["name"]=="MA_5")
        self.assertEqual(ma["status"],"RESEARCH_ONLY")
        self.assertEqual(ma["metrics"]["interval_valid_folds"],0)
        self.assertIsNone(ma["metrics"]["interval_coverage_95"])
        json.dumps([a,b],allow_nan=False)

    def test_information_criteria_groups(self):
        from econometrics_models import likelihood_comparisons
        def candidate(name,d,a,b):
            return {"name":name,"last_fit":{"likelihood_group":{"target":"LOG_RETURN_PP" if not d else "CUMULATIVE_LOG_INDEX_PP",
                    "d":d,"trend":"c" if not d else "n","nobs_effective":60,"burn":d},"aic":a,"bic":b}}
        groups=likelihood_comparisons([candidate("A",0,10.,14.),candidate("B",0,12.,13.),candidate("C",1,-500.,-490.)])
        by={g["group"]["d"]:g["models"] for g in groups}
        self.assertEqual(by[0][0]["delta_aic"],0.)
        self.assertEqual(by[0][1]["delta_aic"],2.)
        self.assertEqual(by[0][0]["delta_bic"],1.)
        self.assertEqual(by[1][0]["delta_aic"],0.)

    def test_real_ar_interval_and_integrated_random_walk(self):
        from econometrics_models import fit_candidate
        rng=np.random.default_rng(2026);x=np.zeros(180)
        for i in range(1,len(x)):x[i]=.45*x[i-1]+rng.normal(0,.01)
        for name in ("AR_2","ARIMA_0_1_0","ARIMA_1_1_0"):
            p,d=fit_candidate(x,name)
            self.assertIsNotNone(d["interval_95"])
            self.assertLessEqual(d["interval_95"][0],p)
            self.assertLessEqual(p,d["interval_95"][1])
            self.assertTrue(d["ar_stationary_component"])
            self.assertTrue(d["ma_invertible"])
            self.assertGreater(d["residual"]["test_lag"],sum(d["order"][::2]))
            json.dumps(d,allow_nan=False)



class AdvancedVolatilityTests(unittest.TestCase):
    def test_multi_horizon_and_tail_gate(self):
        from econometrics_advanced_volatility import evaluate_series, future_variance, tail_metrics, risk_limits
        rng=np.random.default_rng(913)
        values=(rng.normal(0,.02,204)).tolist()
        dates=pd.date_range("2020-01-04",periods=204,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        r=evaluate_series(values,dates,104)
        self.assertEqual(r["training_n"],104)
        self.assertEqual([h["target_windows"] for h in r["candidates"][0]["horizons"]],[100,97,89])
        self.assertEqual(r["candidates"][1]["tails"][0]["kupiec"]["status"],"RESEARCH_ONLY")
        self.assertEqual(r["candidates"][1]["tails"][1]["kupiec"]["status"],"INSUFFICIENT_DATA")
        self.assertAlmostEqual(future_variance(2.,.5,.5,3),4.75)
        q,e=risk_limits(4.,"GARCH_T",6.,.05)
        self.assertLess(e,q)
        self.assertLess(q,0)
        self.assertEqual(tail_metrics([0.]*99,[1.]*99,"EWMA",None,.05)["kupiec"]["status"],"INSUFFICIENT_DATA")
        self.assertEqual(tail_metrics([0.]*100,[1.]*100,"EWMA",None,.05)["christoffersen"]["status"],"SPARSE_TRANSITIONS")

    def test_no_lookahead_gap_and_covariance(self):
        from econometrics_advanced_volatility import evaluate_series, covariance_matrix
        rng=np.random.default_rng(914)
        values=(rng.normal(0,.02,116)).tolist()
        dates=pd.date_range("2020-01-04",periods=116,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        r=evaluate_series(values,dates,104)
        changed=values.copy();changed[108]=.8
        rr=evaluate_series(changed,dates,104,{c["name"]:c["initial_fit"] for c in r["candidates"] if c["name"].startswith("GARCH")})
        self.assertEqual(r["candidates"][1]["variance_pp2"][:5],rr["candidates"][1]["variance_pp2"][:5])
        changed[108]=None
        rr=evaluate_series(changed,dates,104,{c["name"]:c["initial_fit"] for c in r["candidates"] if c["name"].startswith("GARCH")})
        self.assertIsNotNone(rr["candidates"][1]["variance_pp2"][4])
        self.assertTrue(all(x is None for x in rr["candidates"][1]["variance_pp2"][5:]))
        self.assertIsNone(rr["candidates"][1]["horizons"][0]["metrics"])
        cov,eig,tol=covariance_matrix(np.array([[1.,.5],[.5,1.]]),[4.,9.])
        self.assertTrue(np.allclose(cov,[[4.,3.],[3.,9.]]))
        self.assertGreaterEqual(eig,-tol)
        with self.assertRaises(ValueError):covariance_matrix(np.array([[1.,2.],[2.,1.]]),[1.,1.])


    def test_common_grid_origin_and_actual_tail_coverage(self):
        from econometrics_advanced_volatility import build_advanced,validate_advanced,common_anchor
        rng=np.random.default_rng(918)
        dates=pd.date_range("2022-12-03",periods=209,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        self.assertEqual(common_anchor(209),105)
        self.assertEqual(common_anchor(700),180)
        self.assertEqual(common_anchor(104),104)
        self.assertEqual(common_anchor(105),105)
        meta=[{"asset_id":k,"ticker":k,"series":"twd_total_simple_return_proxy"} for k in ("A","B","SHORT")]
        series=[(m,[None]+rng.normal(.001,.025,208).tolist()) for m in meta]
        series[2]=(meta[2],[None]*180+rng.normal(.001,.02,29).tolist())
        panel={"timestamps":dates,"assets":[{"asset_id":m["asset_id"],"kind":"asset","bucket":"global_equity","fund":False} for m in meta]}
        with patch("econometrics_advanced_volatility.validate_panel"),patch("econometrics_advanced_volatility.grid_series",return_value=series):
            report=build_advanced(panel,{})
            self.assertTrue(validate_advanced(report,panel,{}))
        self.assertEqual(report["target_dates"],dates[105:])
        self.assertEqual(report["covariance"]["asset_ids"],["A","B"])
        rows={r["asset_id"]:r for r in report["rows"]}
        for key in ("A","B"):
            row=rows[key]
            self.assertEqual(row["training_n"],104)
            self.assertEqual(row["train_start"],dates[1])
            self.assertEqual(row["train_end"],dates[104])
            ewma=row["candidates"][1]
            self.assertEqual([h["valid_windows"] for h in ewma["horizons"]],[104,101,93])
            self.assertEqual(ewma["tails"][0]["n"],104)
            self.assertEqual(ewma["tails"][0]["kupiec"]["status"],"RESEARCH_ONLY")
            self.assertEqual(ewma["tails"][1]["kupiec"]["status"],"INSUFFICIENT_DATA")
        short=rows["SHORT"]
        self.assertEqual(short["training_n"],0)
        self.assertEqual(short["candidates"][1]["tails"][0]["n"],0)
        self.assertEqual(short["candidates"][1]["tails"][0]["target_n"],104)
        self.assertEqual(report["covariance"]["candidates"][1]["valid_targets"],104)


class RuntimeOptimizationTests(unittest.TestCase):
    def test_exact_cache_and_failure_retry(self):
        from econometrics_runtime import session,fit_profile,timed
        calls=[]
        @fit_profile("RETURN")
        def fake(x,name):
            calls.append(name)
            if name=="AR_2":raise ValueError("synthetic failure")
            return float(np.mean(x)),{"parameters":{"x":1.}}
        x=np.array([.01,.02,.03])
        with session(cache=True) as rt:
            a=timed("test.fixed",fake,x,"AR_1")
            a[1]["parameters"]["x"]=99.
            self.assertEqual(fake(x.copy(),"AR_1")[1]["parameters"]["x"],1.)
            self.assertNotEqual(fake(x+.001,"AR_1")[0],a[0])
            for _ in range(2):
                with self.assertRaises(ValueError):fake(x,"AR_2")
            stats=rt.summary()
        self.assertEqual(calls,["AR_1","AR_1","AR_2","AR_2"])
        ar=next(r for r in stats["fits"] if r["model"]=="AR_1")
        self.assertEqual((ar["requests"],ar["cache_hits"],ar["duplicates"],ar["attempts"]),(3,1,1,2))
        self.assertNotIn("parameters",json.dumps(stats))
        with session(cache=False) as rt:
            fake(x,"AR_1");fake(x,"AR_1")
            self.assertEqual(rt.summary()["fits"][0]["attempts"],2)

    def test_parallel_real_fit_equivalence(self):
        from econometrics_runtime import session
        from econometrics_runtime_parallel import precompute
        from econometrics_models import fit_candidate
        x=np.random.default_rng(731).normal(0,.02,80)
        expected=fit_candidate(x,"AR_1")
        with session(cache=True,workers=2) as rt:
            precompute([("RETURN","AR_1",x)],rt)
            self.assertEqual(rt.parallel_status,"COMPLETE")
            self.assertEqual(fit_candidate(x,"AR_1"),expected)
            self.assertEqual(rt.summary()["fits"][0]["cache_hits"],1)

    def test_incremental_private_report_equivalence(self):
        from econometrics_runtime import session
        dates,nav,market,tx,captured,cfg,bmarket=EconometricsPanelTests().fixture()
        args=(nav,tx,tx,market,bmarket,cfg,captured)
        kwargs={"weeks":14,"observed_at":(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC")}
        with session(cache=False) as cold:
            original=build_report(*args,**kwargs)
        with session(incremental=True) as warm:
            warm.prior=original
            repeated=build_report(*args,**kwargs)
            self.assertEqual(original,repeated)
            self.assertGreater(sum(warm.reused.values()),0)
        with session(incremental=True) as warm:
            forged=copy.deepcopy(original);forged["runtime_reuse"]["source_signature"]="0"*64
            warm.prior=forged
            self.assertEqual(original,build_report(*args,**kwargs))
            self.assertEqual(sum(warm.reused.values()),0)
        forged=copy.deepcopy(original);key=next(iter(forged["runtime_reuse"]["series_fingerprints"]))
        forged["runtime_reuse"]["series_fingerprints"][key]="0"*64
        with self.assertRaises(ValueError):validate_report(forged)



class DiagnosticPerformanceTests(unittest.TestCase):
    def test_holm_and_vectorized_normal_probabilities_match_reference(self):
        import math
        from scipy.stats import norm
        from statsmodels.stats.multitest import multipletests
        from econometrics_diagnostics import holm_adjust,dependence
        rng=np.random.default_rng(2026)
        families=[[0.,1.,.05,.05,.001,.001,.25],*[rng.uniform(size=n) for n in (1,4,8,24,53)]]
        for values in families:
            expected=multipletests(values,alpha=.05,method="holm")[1]
            np.testing.assert_array_equal(holm_adjust(values),expected)
        self.assertEqual(len(holm_adjust([])),0)
        x=rng.normal(size=208)
        dep=dependence(x,(1,4,8,12,24))
        self.assertEqual(dep["status"],"RESEARCH_ONLY")
        for family in ("acf","pacf"):
            rows=dep[family]
            for row in rows:
                expected=float(2*norm.sf(abs(np.float64(row["coefficient"]))*math.sqrt(len(x))))
                self.assertAlmostEqual(row["p_value"],expected,places=15)
                self.assertEqual(row["white_noise_band"],float(norm.ppf(.975)/math.sqrt(len(x))))
        for family in ("acf","pacf","ljung_box","arch_lm"):
            rows=dep[family]
            expected=multipletests([r["p_value"] for r in rows],alpha=.05,method="holm")[1]
            np.testing.assert_array_equal([r["p_value_holm"] for r in rows],expected)
            self.assertEqual([r["significant_holm"] for r in rows],(expected<.05).tolist())

    def test_diagnostic_cache_isolation_specification_and_failed_retry(self):
        from econometrics_runtime import session
        from econometrics_diagnostics import stationarity,dependence
        x=np.random.default_rng(2027).normal(size=104)
        expected=stationarity(x,"c")
        with session(cache=True) as rt:
            first=stationarity(x,"c")
            self.assertEqual(first,expected)
            first["adf"]["p_value"]=-1
            self.assertEqual(stationarity(x.copy(),"c"),expected)
            stationarity(x,"ct")
            stationarity(x+.01,"c")
            d=dependence(x,(1,4,8))
            self.assertEqual(dependence(x.copy(),(1,4,8)),d)
            dependence(x,(1,4,12))
            stats={r["test"]:r for r in rt.summary()["diagnostics"]}
            self.assertEqual((stats["ADF_KPSS"]["requests"],stats["ADF_KPSS"]["cache_hits"],stats["ADF_KPSS"]["attempts"]),(4,1,3))
            self.assertEqual((stats["DEPENDENCE"]["requests"],stats["DEPENDENCE"]["cache_hits"],stats["DEPENDENCE"]["attempts"]),(3,1,2))
        with session(cache=True) as rt:
            with patch("econometrics_diagnostics.adfuller",side_effect=ValueError("synthetic failure")):
                self.assertEqual(stationarity(x,"c")["status"],"DIAGNOSTIC_FAILED")
            self.assertEqual(stationarity(x,"c"),expected)
            self.assertEqual(rt.summary()["diagnostics"][0]["failures"],1)
        with session(cache=False) as rt:
            stationarity(x,"c");stationarity(x,"c")
            self.assertEqual(rt.summary()["diagnostics"][0]["attempts"],2)

    def test_parallel_diagnostics_match_serial(self):
        from econometrics_runtime import session
        from econometrics_diagnostics import diagnose_series
        from econometrics_diagnostics_parallel import prewarm_diagnostics
        x=np.random.default_rng(2028).normal(size=104)
        lags=(1,4,8)
        expected=diagnose_series(x,is_return=True,lags=lags)
        with session(cache=True,workers=2) as rt:
            prewarm_diagnostics([({},x,True),({},x.copy(),True)],52,lags)
            self.assertEqual(rt.diagnostic_parallel_status,"COMPLETE")
            self.assertEqual(diagnose_series(x,is_return=True,lags=lags),expected)
            self.assertEqual(diagnose_series(x.copy(),is_return=True,lags=lags),expected)
            for row in rt.summary()["diagnostics"]:
                self.assertEqual((row["attempts"],row["cache_hits"],row["precomputed"]),(1,2,1))

    def test_validation_still_rejects_forged_holm_and_band(self):
        from econometrics_diagnostics import build_diagnostics,validate_diagnostics
        dates=pd.date_range("2022-01-01",periods=105,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        x=np.random.default_rng(2029).normal(0,.01,104)
        price=np.r_[30.,30.*np.cumprod(1+x)]
        rows=[]
        for i,date in enumerate(dates):
            row=dict.fromkeys(COLUMNS)
            row.update(asset_id="FX",timestamp=date,raw_price=float(price[i]),
                       fx_return=None if i==0 else float(x[i-1]),
                       local_log_return=None if i==0 else float(np.log1p(x[i-1])))
            rows.append([row[k] for k in COLUMNS])
        panel={"assets":[{"asset_id":"FX","ticker":"FX","kind":"fx"}],"rows":rows}
        with patch("econometrics_diagnostics.validate_panel"):
            report=build_diagnostics(panel,lags=(1,4,8))
        self.assertTrue(validate_diagnostics(report,panel))
        for field in ("p_value_holm","white_noise_band"):
            forged=copy.deepcopy(report)
            row=next(r for r in forged["series"] if r["dependence"] is not None)
            row["dependence"]["acf"][0][field]+=.01
            with self.assertRaises(ValueError):validate_diagnostics(forged,panel)



class IncrementalReliabilityTests(unittest.TestCase):
    def fixture(self):
        dates=pd.date_range("2024-01-06",periods=76,freq="W-SAT")
        friday=dates-pd.Timedelta(days=1)
        rng=np.random.default_rng(2041)
        nav={d:float(v) for d,v in zip(dates,1000*np.cumprod(1+rng.normal(.002,.02,len(dates))))}
        price=pd.Series(100*np.cumprod(1+rng.normal(.001,.035,len(dates))),index=friday)
        fx=pd.Series(30*np.cumprod(1+rng.normal(0,.004,len(dates))),index=friday)
        market={"assets":{"B":{"instrument_id":"BTC-USD","currency":"USD","foreign":True,"bucket":"crypto",
                              "calendar":None,"splits":[],"price":price,"source":"synthetic"}},"fx":fx}
        tx=[{"date":dates[2],"type":"buy","ticker":"B","qty":1.,"flow":-100.,"category":"加密貨幣"}]
        cfg={"illustrative_policy":{"proxies":{"crypto":"BTC-USD"},"currency":{"crypto":"USD"}}}
        return (nav,tx,tx,market,({"crypto":price.copy()},fx),cfg,{}),{
            "weeks":75,"observed_at":(dates[-1]+pd.Timedelta(days=2)).tz_localize("UTC")}

    def deterministic_fit(self,train,name):
        # A complete deterministic fit contract, not an assertion of model skill.
        from econometrics_models import ORDERS
        p,d,q=ORDERS[name]
        trend="n" if d else "c"
        pred=float(np.mean(train))
        return pred,{"order":[p,d,q],"trend":trend,"converged":True,"parameters":{"a":float(len(train))},
            "aic":float(len(train)+p+q),"bic":float(len(train)+p+q+1),
            "interval_95":[pred-.05,pred+.05],"ar_stationary_component":True,"ma_invertible":True,
            "min_ar_root_modulus":2. if p else None,"min_ma_root_modulus":2. if q else None,
            "residual":{"n":len(train)-1,"ljung_box4_p":None,"arch_lm4_p":None,"status":"UNAVAILABLE",
                        "test_lag":max(4,p+q+1),"ljung_box_p":None,"arch_lm_p":None,"model_df":p+q},
            "likelihood_group":{"d":d,"trend":trend,"nobs_effective":len(train),"burn":d,
                                "target":"CUMULATIVE_LOG_INDEX_PP" if d else "LOG_RETURN_PP"},"warnings":[]}

    def test_populated_roundtrip_reject_one_asset_and_keep_others(self):
        from econometrics_runtime import session,commit_reuse
        from build_performance_attribution import clean_json
        args,kwargs=self.fixture()
        with patch("econometrics_models.fit_candidate",side_effect=self.deterministic_fit) as model_fit,patch("econometrics_walkforward.return_fit",side_effect=self.deterministic_fit):
            original=build_report(*args,**kwargs)
            old=json.loads(json.dumps(clean_json(original),allow_nan=False))
            complete=[r for r in old["time_series_models"]["rows"] if r["status"]=="RESEARCH_ONLY" and not any(c["failures"] for c in r["candidates"])]
            self.assertGreaterEqual(len(complete),2)
            model_fit.reset_mock()
            with session(incremental=True) as rt:
                rt.prior=old
                result=build_report(*args,**kwargs)
                self.assertEqual(result,original)
                self.assertEqual(rt.incremental_fallbacks,0)
                self.assertGreaterEqual(rt.reused["models"],2)
                self.assertEqual(model_fit.call_count,0)
                self.assertEqual(rt.summary()["incremental_rows_reused"],{})
                commit_reuse(rt)
                self.assertGreaterEqual(rt.summary()["incremental_rows_reused"]["models"],2)
                self.assertEqual(rt.incremental_status,"REUSE_PUBLISHED")
            # Forge only one complete model group's deterministic derived field.
            # Its exact input fingerprint remains identical and must not bypass checks.
            forged=copy.deepcopy(old)
            target=next(r for r in forged["time_series_models"]["rows"] if r["asset_id"]==complete[0]["asset_id"])
            target["candidates"][0]["metrics"]["bias_pp"]+=.01
            model_fit.reset_mock()
            with session(incremental=True) as rt:
                rt.prior=forged
                result=build_report(*args,**kwargs)
                self.assertEqual(result,original)
                self.assertEqual(rt.incremental_fallbacks,0)
                self.assertEqual(rt.reuse_rejected["models"],1)
                self.assertEqual(rt.reuse_reasons["models:MODEL_METRIC"],1)
                self.assertGreater(rt.reused["models"],0)
                self.assertGreater(model_fit.call_count,0)
                self.assertEqual(model_fit.call_count,8*12)
            # A different numeric environment cannot reuse any prior fits.
            old["runtime_reuse"]["numerical_probe"]="0"*64
            with session(incremental=True) as rt:
                rt.prior=old
                self.assertEqual(build_report(*args,**kwargs),original)
                self.assertEqual(rt.incremental_status,"NUMERICAL_PROBE_MISMATCH")
                self.assertFalse(rt.reused)

    def test_safe_fallback_and_accounting(self):
        from econometrics_runtime import session,commit_reuse,safe_reuse_reason,timed
        from econometrics_report import build_report
        secret="private return/asset 123456789"
        self.assertEqual(safe_reuse_reason(ValueError(secret)),"VALIDATION_VALUE_ERROR")
        def fail():
            raise ValueError(secret)
        with session(incremental=True) as rt:
            rt.prior={}
            rt.cache[("fresh",)]={"current":True}
            def attempt(*args,**kwargs):
                if rt.prior is not None:
                    rt.reused["models"]=3
                    rt.reused["walkforward_exact_fit"]=9
                    return timed("validate.models",fail)
                self.assertEqual(rt.cache[("fresh",)],{"current":True})
                return {"fresh":True}
            with patch("econometrics_report._build_report",side_effect=attempt) as build:
                self.assertEqual(build_report(),{"fresh":True})
                self.assertEqual(build.call_count,2)
            self.assertEqual(rt.incremental_fallbacks,1)
            self.assertFalse(rt.reused)
            self.assertEqual(dict(rt.abandoned_reuse),{"models":3,"walkforward_exact_fit":9})
            commit_reuse(rt)
            report=rt.summary()
            self.assertEqual(report["incremental_rows_reused"],{})
            self.assertEqual(report["incremental_predictions_reused"],0)
            self.assertEqual(report["incremental_status"],"FULL_REBUILD_PUBLISHED")
            self.assertEqual(report["incremental_rejection_reasons"]["fallback:validate.models:VALIDATION_VALUE_ERROR"],1)
            self.assertNotIn(secret,json.dumps(report))
        # Unrelated failure without consuming prior results is not retried.
        with session(incremental=True) as rt:
            rt.prior={}
            with patch("econometrics_report._build_report",side_effect=ValueError("unrelated")) as build:
                with self.assertRaises(ValueError):build_report()
                self.assertEqual(build.call_count,1)

    def test_walkforward_scalar_reuse_validated_and_changed_window(self):
        from econometrics_runtime import session,prepare_incremental,prior_prediction,has_reuse
        from econometrics_walkforward import grid_series,training_at,SPECS
        args,kwargs=self.fixture()
        with patch("econometrics_models.fit_candidate",side_effect=self.deterministic_fit),patch("econometrics_walkforward.return_fit",side_effect=self.deterministic_fit):
            original=build_report(*args,**kwargs)
        panel=copy.deepcopy(original["panel"]);cross=original["cross_asset_summary"]
        meta,values=next((m,v) for m,v in grid_series(panel,cross) if any(training_at(v,i,"EXPANDING",52) is not None for i in range(len(v)-26,len(v))))
        i=next(i for i in range(len(values)-26,len(values)) if training_at(values,i,"EXPANDING",52) is not None)
        _,train=training_at(values,i,"EXPANDING",52)
        # Only a later realized target is changed; the earlier training vector stays exact.
        asset_index=COLUMNS.index("asset_id");date_index=COLUMNS.index("timestamp")
        from econometrics_volatility import FIELDS
        field_index=COLUMNS.index(FIELDS[meta["series"]])
        for row in panel["rows"]:
            if row[asset_index]==meta["asset_id"] and row[date_index]==panel["timestamps"][-1]:
                row[field_index]=float(row[field_index])+.01
                break
        with session(incremental=True) as rt:
            rt.prior=original
            prepare_incremental(panel,cross)
            self.assertFalse(has_reuse("models",meta["asset_id"]))
            self.assertFalse(has_reuse("walkforward",meta["asset_id"]))
            expected=self.deterministic_fit(train,"AR_1")[0]
            self.assertEqual(prior_prediction("RETURN","AR_1",train),expected)
            self.assertIsNone(prior_prediction("RETURN","AR_1",train+.000123))



class PanelFactorResearchTests(unittest.TestCase):
    def fixture(self):
        from econometrics_panel_factor import BENCHMARKS,FEATURES
        dates=pd.date_range("2022-01-01",periods=78,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        rng=np.random.default_rng(145147)
        assets=[];cross=[];rows=[]
        for i in range(16):
            aid=f"asset:{i}"
            assets.append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":i==15})
            cross.append({"asset_id":aid,"duplicate_identity":i==14})
            x=rng.normal(size=(len(dates),3))
            y=np.r_[.0,x[:-1]@np.array([.008,-.005,.003])+rng.normal(0,.006,len(dates)-1)]
            for j,t in enumerate(dates):
                r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=t,twd_total_return_proxy=float(y[j]))
                r.update({k:float(v) for k,v in zip(FEATURES,x[j])})
                rows.append([r[k] for k in COLUMNS])
        for aid in BENCHMARKS:
            assets.append({"asset_id":aid,"kind":"benchmark","bucket":"global_equity","fund":False})
            for t,y in zip(dates,rng.normal(.001,.02,len(dates))):
                r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=t,twd_total_return_proxy=float(y))
                rows.append([r[k] for k in COLUMNS])
        return {"assets":assets,"timestamps":dates,"rows":rows},{"rows":cross}

    def test_common_horizon_compounding_and_gap(self):
        from econometrics_panel_factor import sample_grid,HORIZONS
        panel,cross=self.fixture();dates=panel["timestamps"]
        groups,bench,sample=sample_grid(panel,cross)
        self.assertEqual(sample["entities"],14)
        self.assertEqual(sample["dates"],len(dates)-12)
        self.assertEqual(sample["observations"],14*(len(dates)-12))
        self.assertEqual(sample["feature_end"],dates[-13])
        ix=COLUMNS.index("twd_total_return_proxy")
        raw={(r[0],r[1]):r[ix] for r in panel["rows"]}
        a=groups[dates[0]][0]
        for j,h in enumerate(HORIZONS):
            self.assertAlmostEqual(a[4+j],np.prod([1+raw[a[0],d] for d in dates[1:h+1]])-1)
        for r in panel["rows"]:
            if r[0]==a[0] and r[1]==dates[12]:r[ix]=None
        changed,_,_=sample_grid(panel,cross)
        self.assertNotIn(a[0],[r[0] for r in changed[dates[0]]])
        self.assertIn(a[0],[r[0] for r in changed[dates[12]]])

    def test_factor_phases_and_contract(self):
        from econometrics_panel_factor import build_panel_factor_research,validate_panel_factor_research
        panel,cross=self.fixture()
        with patch("econometrics_panel_factor.validate_panel"):
            result=build_panel_factor_research(panel,cross)
            self.assertTrue(validate_panel_factor_research(json.loads(json.dumps(result,allow_nan=False)),panel,cross))
            forged=copy.deepcopy(result);forged["factor_power"]["horizons"][0]["factors"][0]["weekly"][0]["ic"]=.99
            with self.assertRaises(ValueError):validate_panel_factor_research(forged,panel,cross)
        for k in ("fama_macbeth","multi_horizon","factor_power"):
            self.assertEqual(result[k]["status"],"RESEARCH_ONLY")
            self.assertEqual([r["weeks"] for r in result[k]["horizons"]],[1,4,12])
            self.assertEqual([r["hac_lag"] for r in result[k]["horizons"]],[4,4,11])
        f=result["fama_macbeth"]["horizons"][0]
        self.assertEqual(f["valid_dates"],66)
        self.assertGreater(f["means"][1]["coefficients"][0]["coefficient"],.006)
        self.assertLess(f["means"][2]["coefficients"][0]["coefficient"],-.003)
        self.assertTrue(all(m["nobs"]==result["sample"]["observations"] for h in result["multi_horizon"]["horizons"] for m in h["models"] if m["status"]=="RESEARCH_ONLY"))
        factor=result["factor_power"]["horizons"][0]["factors"][0]
        self.assertGreater(factor["ic"]["coefficients"][0]["coefficient"],0.)
        self.assertGreater(factor["rank_ic"]["coefficients"][0]["coefficient"],0.)
        self.assertEqual(factor["benchmark_alpha"]["status"],"RESEARCH_ONLY")
        self.assertIn("p_value_holm",factor["benchmark_alpha"]["coefficients"][0])
        self.assertFalse(result["forecast_permission"])

    def test_missing_benchmark_and_noncontiguous_inference(self):
        from econometrics_panel_factor import sample_grid,factor_power,mean_hac,spread
        panel,cross=self.fixture()
        panel["rows"]=[r for r in panel["rows"] if r[0]!="benchmark:taiwan_equity"]
        groups,bench,_=sample_grid(panel,cross)
        result=factor_power(groups,bench)
        self.assertEqual(result["horizons"][0]["factors"][0]["benchmark_alpha"]["inference_status"],"INCOMPLETE_BENCHMARK_MATCH")
        dates=panel["timestamps"][:60];del dates[20]
        m=mean_hac(dates,np.arange(len(dates),dtype=float),12,"x")
        self.assertEqual(m["inference_status"],"NONCONTIGUOUS_ORIGINS")
        self.assertIsNone(m["coefficients"][0]["p_value"])
        self.assertEqual(spread(np.ones(12),np.arange(12)),(None,None,None))
        gross,nlo,nhi=spread(np.array([0,0,0,0,1,2,3,4,5,6,6,6]),np.arange(12))
        self.assertEqual((nlo,nhi),(4,3))
        self.assertAlmostEqual(gross,8.5)



class PanelOOSTests(unittest.TestCase):
    def fixture(self):
        from econometrics_panel_regression import FEATURES
        dates=pd.date_range("2022-01-01",periods=154,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        rng=np.random.default_rng(154156)
        assets=[];cross=[];rows=[]
        for i in range(16):
            aid=f"asset:{i}"
            assets.append({"asset_id":aid,"kind":"asset","bucket":"global_equity","fund":i==15})
            cross.append({"asset_id":aid,"duplicate_identity":i==14})
            x=rng.normal(size=(len(dates),3))
            y=np.r_[0.,x[:-1]@np.array([.012,-.008,.005])+rng.normal(0,.003,len(dates)-1)]
            for t,z,v in zip(dates,x,y):
                r=dict.fromkeys(COLUMNS)
                r.update(asset_id=aid,timestamp=t,twd_total_return_proxy=float(v))
                r.update({k:float(q) for k,q in zip(FEATURES,z)})
                rows.append([r[k] for k in COLUMNS])
        aid="benchmark:global_equity"
        assets.append({"asset_id":aid,"ticker":"VT","source":"synthetic adjusted proxy","kind":"benchmark","bucket":"global_equity","fund":False})
        for t,v in zip(dates,rng.normal(.006,.006,len(dates))):
            r=dict.fromkeys(COLUMNS);r.update(asset_id=aid,timestamp=t,twd_total_return_proxy=float(v))
            rows.append([r[k] for k in COLUMNS])
        return {"assets":assets,"timestamps":dates,"rows":rows},{"rows":cross}

    def test_purged_cutoff_and_matched_metrics(self):
        from econometrics_panel_oos import build_panel_oos,validate_panel_oos,MODELS
        panel,cross=self.fixture()
        with patch("econometrics_panel_oos.validate_panel"):
            out=build_panel_oos(panel,cross)
            self.assertTrue(validate_panel_oos(json.loads(json.dumps(out,allow_nan=False)),panel,cross))
            forged=copy.deepcopy(out)
            forged["walkforward"]["folds"][0]["last_train_label_end"]=forged["walkforward"]["folds"][0]["fit_origin"]
            with self.assertRaises(ValueError):validate_panel_oos(forged,panel,cross)
        self.assertEqual(out["candidate_entities"],14)
        self.assertEqual(out["holdout"]["scheduled_folds"],1)
        self.assertEqual(out["walkforward"]["scheduled_folds"],13)
        self.assertEqual(out["walkforward"]["valid_folds"],13)
        self.assertEqual(out["holm_family_size"],18)
        for name,n in (("holdout",26),("walkforward",52)):
            p=out[name]
            self.assertEqual(p["status"],"RESEARCH_ONLY")
            self.assertEqual(len(p["target_origins"]),n)
            for f in p["folds"]:
                self.assertEqual((pd.Timestamp(f["fit_origin"])-pd.Timestamp(f["last_train_label_end"])).days,7)
                self.assertEqual((pd.Timestamp(f["fit_origin"])-pd.Timestamp(f["train_end"])).days,91)
                self.assertEqual(f["purged_origin_count"],12)
                self.assertEqual([m["name"] for m in f["models"]],list(MODELS))
                self.assertEqual(len(f["train_entities"]),14)
                for o in f["origins"]:
                    self.assertEqual(o["matched_entities"],14)
                    self.assertEqual(o["predicted_entities"],14)
            for h in p["horizons"]:
                self.assertEqual(h["matched_origins"],n)
                self.assertEqual(h["matched_observations"],n*14)
                self.assertEqual(len(h["loss_tests"]),3)
                self.assertTrue(all("p_value_holm" in t for t in h["loss_tests"]))
            m=next(m for m in p["horizons"][0]["scores"] if m["name"]=="POOLED_OLS")
            self.assertGreater(m["oos_r2_vs_train_mean"],.5)
            self.assertGreater(m["rank_ic"],.5)
        self.assertEqual(sum(g["scheduled_origins"] for g in out["regime"]["groups"]),52)
        self.assertEqual(out["regime"]["status"],"RESEARCH_ONLY")
        self.assertFalse(out["forecast_permission"])

    def test_future_mutation_keeps_first_fold_predictions_and_regime(self):
        from econometrics_panel_oos import panel_inputs,run_protocol
        panel,cross=self.fixture()
        ids,dates,x,y,g=panel_inputs(panel,cross)
        before,_=run_protocol("PURGED_EXPANDING",dates,x,y,g)
        origin=before[0]["fit_origin"]
        next_week=dates[dates.index(origin)+1]
        # Change only future realized data. Missing test labels must not remove
        # an otherwise eligible prediction, or change the earlier fit/regime.
        ix=COLUMNS.index("twd_total_return_proxy")
        aid=before[0]["origins"][0]["rows"][0]["asset_id"]
        changed=copy.deepcopy(panel)
        for r in changed["rows"]:
            if r[1]==next_week and r[0] in (aid,"benchmark:global_equity"):
                r[ix]=None if r[0]==aid else .9
        _,d,xx,yy,gg=panel_inputs(changed,cross)
        after,_=run_protocol("PURGED_EXPANDING",d,xx,yy,gg)
        self.assertEqual(before[0]["models"],after[0]["models"])
        self.assertEqual(before[0]["sample_sha256"],after[0]["sample_sha256"])
        a,b=before[0]["origins"][0],after[0]["origins"][0]
        self.assertEqual(a["regime"],b["regime"])
        self.assertEqual(a["predicted_entities"],b["predicted_entities"])
        self.assertEqual(a["matched_entities"]-1,b["matched_entities"])
        self.assertEqual([(r["asset_id"],r["predictions"]) for r in a["rows"]],
                         [(r["asset_id"],r["predictions"]) for r in b["rows"]])
        self.assertIsNone(next(r["actual"] for r in b["rows"] if r["asset_id"]==aid))

    def test_insufficient_history_and_gap_inference(self):
        from econometrics_panel_oos import build_panel_oos,mean_loss_test
        panel,cross=self.fixture()
        panel["timestamps"]=panel["timestamps"][:40]
        panel["rows"]=[r for r in panel["rows"] if r[1] in set(panel["timestamps"])]
        with patch("econometrics_panel_oos.validate_panel"):
            result=build_panel_oos(panel,cross)
        for k in ("holdout","walkforward","regime"):
            self.assertEqual(result[k]["status"],"INSUFFICIENT_DATA")
        self.assertTrue(all(not f["models"] for f in result["walkforward"]["folds"]))
        dates=pd.date_range("2022-01-01",periods=30,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        del dates[10]
        t=mean_loss_test(dates,list(range(len(dates))),12)
        self.assertEqual(t["inference_status"],"NONCONTIGUOUS_ORIGINS")
        self.assertIsNone(t["p_value"])



class OOSResearchExtensionsTests(unittest.TestCase):
    def test_regime_audit_ablation_and_validation(self):
        from econometrics_panel_oos import build_panel_oos
        from econometrics_oos_extensions import build_oos_extensions,validate_oos_extensions,regime_audit
        panel,cross=PanelOOSTests().fixture()
        alignment={"rows":[{"bucket":"global_equity","status":"SHARED_ONLY","reason":"synthetic"}]}
        with patch("econometrics_panel_oos.validate_panel"):
            oos=build_panel_oos(panel,cross)
            report=build_oos_extensions(panel,cross,oos,alignment)
            self.assertTrue(validate_oos_extensions(json.loads(json.dumps(report,allow_nan=False)),panel,cross,oos,alignment))
            corrupt=copy.deepcopy(report)
            corrupt["ablation"]["horizons"][0]["models"][0]["variants"][1]["mse"]=99.
            with self.assertRaises(ValueError):
                validate_oos_extensions(corrupt,panel,cross,oos,alignment)
        audit=report["regime_audit"]
        self.assertEqual(audit["classified_origins"],52)
        self.assertEqual(sum(g["origins"] for g in audit["groups"]),52)
        ab=report["ablation"]
        self.assertEqual(ab["holm_family_size"],27)
        self.assertEqual(len(ab["folds"]),13)
        self.assertEqual(ab["horizons"][0]["matched_origins"],52)
        model=ab["horizons"][0]["models"][0]
        self.assertAlmostEqual(model["variants"][0]["mse"],oos["walkforward"]["horizons"][0]["scores"][2]["mse"])
        self.assertGreater(model["variants"][1]["test"]["coefficient"],0.)
        self.assertEqual(ab["folds"][0]["sample_sha256"],oos["walkforward"]["folds"][0]["sample_sha256"])
        changed=copy.deepcopy(panel)
        gap=oos["walkforward"]["target_origins"][0]
        ix=COLUMNS.index("twd_total_return_proxy")
        for r in changed["rows"]:
            if r[0]=="benchmark:global_equity" and r[1]==gap:r[ix]=None
        with patch("econometrics_panel_oos.validate_panel"):
            after=build_panel_oos(changed,cross)
        audit=regime_audit(changed,after,alignment)
        self.assertEqual(audit["reason_counts"]["BENCHMARK_RETURN_GAP"],26)
        self.assertEqual(audit["classified_origins"],26)
        self.assertEqual(audit["origins"][0]["missing"][0]["date"],gap)
        self.assertEqual(after["walkforward"]["horizons"],oos["walkforward"]["horizons"])

    def test_sort_membership_independent_of_future_labels(self):
        from econometrics_oos_extensions import ranking
        rows=[]
        for i in range(12):
            vals=[float(i)/100]*3
            rows.append({"asset_id":str(i),"predictions":[[0.]*3,[.01]*3,vals,vals,vals],"actual":vals.copy()})
        o={"feature_date":"2026-01-03","rows":rows}
        oos={"walkforward":{"folds":[{"origins":[o]}]}}
        before=ranking(oos)["weekly"][0]["horizons"][0]["models"][0]
        rows[-1]["actual"]=None
        after=ranking(oos)["weekly"][0]["horizons"][0]["models"][0]
        self.assertEqual(before["high_ids"],after["high_ids"])
        self.assertEqual(before["low_ids"],after["low_ids"])
        self.assertEqual(after["reason"],"MISSING_GROUP_LABEL")
        self.assertIsNone(after["spread"])

    def test_fixed_midpoint_break_and_purge(self):
        from econometrics_oos_extensions import break_test
        dates=pd.date_range("2020-01-04",periods=100,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        rng=np.random.default_rng(159)
        records=[]
        for i in range(100):
            b=np.array([.01,-.02,.03]) if i<50 else np.array([-.03,.04,.01])
            for j in range(14):
                x=rng.normal(size=3)
                y=float(x@b+rng.normal(0,.003))
                records.append((i,str(j),*map(float,x),y,y,y))
        result=break_test(dates,records,12)
        self.assertEqual(result["split_date"],dates[50])
        self.assertEqual(result["early_dates"],38)
        self.assertEqual(result["late_dates"],50)
        self.assertEqual(result["purged_dates"],12)
        self.assertEqual(result["status"],"DESCRIPTIVE")
        self.assertLess(result["p_value"],.01)
        self.assertAlmostEqual(result["difference"][0],-.04,places=2)
        self.assertEqual(break_test(dates,[r for r in records if r[0]<40],12)["status"],"INSUFFICIENT_DATA")



class BenchmarkRecoveryTests(unittest.TestCase):
    def test_isolated_sources_and_same_symbol_retry(self):
        import requests
        from performance_benchmark_alignment import shared_adjusted_market
        from performance_total_return import policy_config
        from performance_benchmark_governance import benchmark_interval
        from econometrics_benchmark_recovery import source_sections
        earliest=pd.Timestamp("2022-11-01")
        short=pd.Timestamp("2026-01-01")
        dates=pd.date_range("2022-11-01","2026-11-27",freq="B")
        px=pd.Series(np.linspace(100,140,len(dates)),index=dates)
        def loader(symbol,begin,adjusted=False,*,host="query1.finance.yahoo.com"):
            self.assertEqual(adjusted,symbol not in ("BTC-USD","TWD=X"))
            if symbol=="VT" and host=="query1.finance.yahoo.com":
                response=requests.Response();response.status_code=429
                raise requests.HTTPError("private provider payload",response=response)
            if symbol=="0050.TW":
                return px,{},"USD"  # always wrong currency
            if symbol=="BOXX" and begin==earliest:
                raise requests.Timeout("private provider payload")
            return px.loc[begin:],{},"TWD" if symbol=="TWD=X" else "USD"
        with patch("performance_total_return.yahoo_chart",side_effect=loader):
            (prices,fx),audit=shared_adjusted_market(earliest,short_earliest=short)
        self.assertEqual(audit["status"],"PARTIAL_SOURCE")
        self.assertEqual(audit["available_series"],5)
        self.assertIn("global_equity",prices)
        self.assertNotIn("taiwan_equity",prices)
        self.assertTrue(fx.equals(px))
        rows={r["symbol"]:r for r in audit["source_audit"]}
        self.assertEqual(rows["VT"]["source"],"YAHOO_QUERY2")
        self.assertEqual(rows["VT"]["attempts"][0]["reason"],"HTTP_429")
        self.assertEqual(rows["BOXX"]["first_quote"],str(short.date()))
        self.assertEqual(len(rows["0050.TW"]["attempts"]),4)
        self.assertNotIn("private provider payload",json.dumps(audit,allow_nan=False))
        recovery,isolation=source_sections(audit)
        self.assertEqual(recovery["recovered_series"],2)
        self.assertEqual(isolation["unavailable_buckets"],["taiwan_equity"])
        # Composite benchmark cannot silently renormalize missing positive weights.
        with self.assertRaises(ValueError):
            benchmark_interval(policy_config({}),(prices,fx),pd.Timestamp("2026-11-20"),pd.Timestamp("2026-11-27"))

    def test_weekly_coverage_and_regime_revalidation(self):
        from econometrics_panel_oos import build_panel_oos
        from econometrics_oos_extensions import regime_audit
        from econometrics_benchmark_recovery import build_benchmark_recovery,validate_benchmark_recovery
        panel,cross=PanelOOSTests().fixture()
        dates=panel["timestamps"];ix=COLUMNS.index("twd_total_return_proxy")
        factor={"factor_power":{"horizons":[{"factors":[{"benchmark_alpha":{"status":"INSUFFICIENT_DATA"}}]}]}}
        robust={"status":"INSUFFICIENT_DATA"}
        with patch("econometrics_panel_oos.validate_panel"):
            oos=build_panel_oos(panel,cross)
            ext={"regime_audit":regime_audit(panel,oos,{"rows":[]})}
            value=build_benchmark_recovery({},panel,oos,ext,factor,robust)
            self.assertTrue(validate_benchmark_recovery(json.loads(json.dumps(value,allow_nan=False)),panel,oos,ext,factor,robust))
            row=value["coverage"]["series"][0]
            self.assertEqual(row["ticker"],"VT")
            self.assertEqual(row["expected_returns"],153)
            self.assertEqual(row["valid_returns"],153)
            self.assertEqual(row["longest_contiguous_returns"],153)
            self.assertEqual(row["valid_26w_windows"],128)
            self.assertEqual(value["revalidation"]["classified_origins"],52)
            corrupted=copy.deepcopy(value);corrupted["coverage"]["series"][0]["valid_returns"]=0
            with self.assertRaises(ValueError):validate_benchmark_recovery(corrupted,panel,oos,ext,factor,robust)
            # Fail only the benchmark. Preserve asset scores and expose missing marks.
            gap=oos["walkforward"]["target_origins"][0]
            for r in panel["rows"]:
                if r[0]=="benchmark:global_equity" and r[1]==gap:r[ix]=None
            after=build_panel_oos(panel,cross)
            ext={"regime_audit":regime_audit(panel,after,{"rows":[]})}
            value=build_benchmark_recovery({},panel,after,ext,factor,robust)
            self.assertEqual(value["coverage"]["series"][0]["valid_returns"],152)
            self.assertEqual(value["revalidation"]["classified_origins"],26)
            self.assertEqual(value["revalidation"]["unknown_origins"],26)
            self.assertEqual(after["walkforward"]["horizons"],oos["walkforward"]["horizons"])



class CalendarEconomicTests(unittest.TestCase):
    def test_verified_closure_exact_mark(self):
        from performance_calendar import required_session
        from performance_coverage import quote,CoverageIssue
        from econometrics_calendar_economic import calendar_audit
        for d in ("2023-01-18","2023-01-20","2023-01-27","2023-01-29"):
            self.assertEqual(required_session("XTAI",pd.Timestamp(d)),pd.Timestamp("2023-01-17"))
        self.assertEqual(required_session("XTAI",pd.Timestamp("2023-01-30")),pd.Timestamp("2023-01-30"))
        px=pd.Series([100.],index=pd.DatetimeIndex(["2023-01-17"]))
        self.assertEqual(quote(px,pd.Timestamp("2023-01-27"),7,"0050.TW","test",calendar="XTAI"),100.)
        with self.assertRaises(CoverageIssue):
            quote(pd.Series([100.],index=pd.DatetimeIndex(["2023-01-16"])),pd.Timestamp("2023-01-27"),7,"0050.TW","test",calendar="XTAI")
        rows=[]
        for d in ("2023-01-21","2023-01-28"):
            r=dict.fromkeys(COLUMNS);r.update(asset_id="benchmark:taiwan_equity",timestamp=d,price_date="2023-01-17",adjusted_price=100.)
            rows.append([r[k] for k in COLUMNS])
        panel={"assets":[{"asset_id":"benchmark:taiwan_equity","ticker":"0050.TW","kind":"benchmark"}],"rows":rows}
        result=calendar_audit(panel)
        self.assertEqual(result["matched_marks"],2)
        self.assertEqual(result["status"],"RESEARCH_ONLY")

    def test_inception_denominator_preserves_raw_counts(self):
        from econometrics_calendar_economic import inception_audit
        dates=pd.date_range("2022-12-03",periods=9,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        missing=[{"date":d,"reason":"Missing required session"} for d in dates[1:5]]
        rows={"series":[{"ticker":"BOXX","expected_returns":8,"valid_returns":4,"missing_returns":4,"missing":missing},
                        {"ticker":"UNKNOWN","expected_returns":8,"valid_returns":4,"missing_returns":4,"missing":missing}]}
        result=inception_audit(rows,dates)
        a,b=result["series"]
        self.assertEqual((a["raw_expected"],a["pre_inception"],a["eligible_expected"],a["unresolved"]),(8,4,4,0))
        self.assertEqual(a["status"],"RESEARCH_ONLY")
        self.assertEqual(b["unresolved"],4)
        self.assertEqual(rows["series"][0]["expected_returns"],8)

    def test_extended_regime_and_delayed_sort(self):
        from econometrics_panel_oos import build_panel_oos
        from econometrics_calendar_economic import extended_regime,sort_backtest,roundtrip
        panel,cross=PanelOOSTests().fixture()
        with patch("econometrics_panel_oos.validate_panel"):
            oos=build_panel_oos(panel,cross)
        ext=extended_regime(panel,cross,oos)
        self.assertEqual(ext["extended_origins"],104)
        self.assertEqual(ext["scheduled_folds"],26)
        self.assertEqual([s["scheduled_origins"] for s in ext["scopes"]],[52,104,52])
        self.assertEqual(ext["scopes"][0]["groups"],oos["regime"]["groups"])
        for f in ext["folds"]:
            if f["last_train_label_end"]:self.assertLessEqual(f["last_train_label_end"],f["label_cutoff"])
        result=sort_backtest(panel,oos)
        self.assertEqual([h["scheduled_blocks"] for h in result["horizons"]],[52,13,5])
        h=result["horizons"][0]
        self.assertGreaterEqual(h["matched_blocks"],4)
        b=h["blocks"][0]
        self.assertEqual((pd.Timestamp(b["entry"])-pd.Timestamp(b["origin"])).days,7)
        self.assertEqual((pd.Timestamp(b["exit"])-pd.Timestamp(b["entry"])).days,7)
        self.assertAlmostEqual(roundtrip(.1,25),1.1*(1-.0025)/(1+.0025)-1)
        for scenario in h["scenarios"]:
            for m in scenario["metrics"]:
                self.assertLess(m["mean_net"],m["mean_gross"])
        self.assertIsNotNone(b["gross"])
        # Delayed holding-period loss of a label must not change group membership.
        changed=copy.deepcopy(panel)
        aid=b["groups"]["POOLED_OLS"][0]
        ix=COLUMNS.index("twd_total_return_proxy")
        for r in changed["rows"]:
            if r[0]==aid and r[1]==b["exit"]:r[ix]=None
        after=sort_backtest(changed,oos)["horizons"][0]["blocks"][0]
        self.assertEqual(after["groups"],b["groups"])
        self.assertEqual(after["status"],"MISSING_HOLDING_RETURN")
        self.assertIsNone(after["gross"])
        self.assertEqual(after["net"],[])



class EconomicExtensionsTests(unittest.TestCase):
    def fixture(self):
        dates=pd.date_range("2023-01-07",periods=70,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        assets=[{"asset_id":f"asset:{i}","ticker":str(i),"kind":"asset","bucket":"global_equity" if i<6 else "taiwan_equity","currency":"USD" if i<6 else "TWD"} for i in range(12)]
        assets.extend([{"asset_id":"benchmark:global_equity","ticker":"VT","kind":"benchmark","bucket":"global_equity","currency":"USD"},
                       {"asset_id":"benchmark:taiwan_equity","ticker":"0050.TW","kind":"benchmark","bucket":"taiwan_equity","currency":"TWD"}])
        rows=[];origins=[]
        for t,d in enumerate(dates):
            for j,a in enumerate(assets):
                r=dict.fromkeys(COLUMNS)
                r.update(asset_id=a["asset_id"],timestamp=d,twd_total_return_proxy=float(.002+.0002*j+.007*np.sin(t*.7+j*.31)),
                         market_beta_52w=1.+j*.02,realized_vol_annual_26w=.2+j*.01,momentum_1m=.01*j,momentum_3m=.02*j)
                rows.append([r[k] for k in COLUMNS])
            if t<52:
                pred=[]
                for j,a in enumerate(assets[:12]):
                    x=float(((j+t//4)%12)/1000)
                    pred.append({"asset_id":a["asset_id"],"predictions":[[0.]*3,[.002]*3,[x]*3,[x+.0001*j]*3,[x-.0001*j]*3],"actual":[.01]*3})
                origins.append({"feature_date":d,"rows":pred})
        return {"timestamps":dates,"assets":assets,"rows":rows},{"walkforward":{"folds":[{"origins":origins}]}}

    def test_self_financing_and_no_unnecessary_trades(self):
        from econometrics_economic_extensions import rebalance
        holdings,buy,sell,fee=rebalance({},1.,{"a":.5,"b":.5},.0025)
        self.assertAlmostEqual(sum(holdings.values()),1/1.0025)
        self.assertAlmostEqual(buy+fee,1.)
        self.assertEqual(sell,0.)
        wealth=sum(holdings.values())
        same,buy,sell,fee=rebalance(holdings,wealth,{"a":.5,"b":.5},.0025)
        self.assertAlmostEqual(buy+sell+fee,0.,places=12)
        moved,buy,sell,fee=rebalance(same,wealth,{"b":1.},.0025)
        self.assertAlmostEqual(sum(moved.values())+fee,wealth)
        self.assertAlmostEqual(fee,.0025*(buy+sell))
        self.assertAlmostEqual(sell,same["a"])

    def test_common_paths_risk_alpha_and_grid(self):
        from econometrics_economic_extensions import build_economic_extensions,validate_economic_extensions
        panel,oos=self.fixture()
        out=build_economic_extensions(panel,oos)
        self.assertTrue(validate_economic_extensions(json.loads(json.dumps(out,allow_nan=False)),panel,oos))
        self.assertEqual([h["weeks"] for h in out["turnover"]["horizons"]],[1,4,12])
        self.assertEqual([h["holding_weeks"] for h in out["turnover"]["horizons"]],[52,52,60])
        empty=build_economic_extensions(panel,{"walkforward":{"folds":[]}})
        self.assertEqual([h["weeks"] for h in empty["turnover"]["horizons"]],[1,4,12])
        self.assertEqual([h["holding_weeks"] for h in empty["turnover"]["horizons"]],[0,0,0])
        self.assertTrue(all(h["status"]=="INSUFFICIENT_DATA" for h in empty["turnover"]["horizons"]))
        self.assertEqual([h["completed_blocks"] for h in out["turnover"]["horizons"]],[52,13,5])
        self.assertEqual([h["complete_scenarios"] for h in out["sensitivity"]["horizons"]],[18]*3)
        for h in out["turnover"]["horizons"]:
            names={m["name"]:m for m in h["models"]}
            self.assertEqual(len(names),6)
            self.assertEqual(names["VT"]["internal_two_way_turnover"],0.)
            self.assertEqual(names["BUY_HOLD"]["rebalance_count"],0)
            for m in names.values():
                self.assertAlmostEqual(np.prod([1+w["return"] for w in m["path"]])-1,m["net_return"])
                self.assertTrue(all(abs(w["residual"])<1e-10 for w in m["path"]))
                self.assertAlmostEqual(m["internal_one_way_turnover"]*2,m["internal_two_way_turnover"])
            self.assertEqual(len(names["VT"]["path"]),h["weeks"]*h["completed_blocks"])
        for h in out["relative"]["horizons"]:
            self.assertEqual(len(h["scenarios"]),3)
            for a,b in zip(h["scenarios"],h["scenarios"][1:]):
                self.assertTrue(all(x["net_return"]>=y["net_return"] for x,y in zip(a["models"],b["models"])))
        for h in out["risk"]["horizons"]:
            self.assertEqual(len(h["models"]),18)
            same=next(m for m in h["models"] if m["name"]==m["benchmark"]=="VT")
            self.assertEqual(same["tracking_error"],0.)
            self.assertIsNone(same["information_ratio"])
            self.assertLessEqual(same["max_drawdown"],0.)
        for h in out["attribution"]["horizons"]:
            for m in h["models"]:
                self.assertAlmostEqual(m["mean_active"],sum(m["bucket_contributions"].values())+m["friction_contribution"])
                self.assertLess(abs(m["reconciliation"]),1e-10)
                self.assertTrue(all(abs(sum(e["bucket_weights"].values())-1.)<1e-10 for e in m["exposures"]))
        forged=copy.deepcopy(out);forged["turnover"]["horizons"][0]["models"][0]["net_return"]+=.01
        with self.assertRaises(ValueError):validate_economic_extensions(forged,panel,oos)

    def test_future_gap_blocks_common_path_without_reselecting(self):
        from econometrics_economic_extensions import inputs,schedule,simulate
        panel,oos=self.fixture()
        dates,rows,meta,origins=inputs(panel,oos)
        plans=schedule(dates,origins,4,1,25)
        a=next(iter(plans[0]["targets"]["POOLED_OLS"]))
        rows[(a,dates[plans[0]["entry_i"]+1])]["twd_total_return_proxy"]=None
        self.assertEqual(plans,schedule(dates,origins,4,1,25))
        out=simulate(dates,rows,meta,plans,25,detail=True)
        self.assertEqual(out["status"],"INSUFFICIENT_DATA")
        self.assertEqual(out["reason"],"MISSING_COMMON_HOLDING_RETURN")
        self.assertEqual(out["models"],[])



class RiskEconomicTests(unittest.TestCase):
    def test_matching_uses_only_signal_history(self):
        from econometrics_risk_economic import risk_pair,CASH
        from econometrics_economic_extensions import inputs
        panel,oos=EconomicExtensionsTests().fixture()
        dates,rows,_,_=inputs(panel,oos)
        model={"asset:0":.5,"asset:1":.5}
        base={f"asset:{i}":1/12 for i in range(12)}
        for mode in ("VOLATILITY","BETA"):
            match=risk_pair(mode,model,base,rows,dates,30)
            self.assertIsNotNone(match)
            a,b,info=match
            self.assertAlmostEqual(sum(a.values()),1.)
            self.assertAlmostEqual(sum(b.values()),1.)
            self.assertAlmostEqual(info["model_raw"]*info["model_scale"],info["target"])
            self.assertAlmostEqual(info["base_raw"]*info["base_scale"],info["target"])
            self.assertGreaterEqual(a[CASH],-1e-12)
            self.assertGreaterEqual(b[CASH],-1e-12)
            modified=copy.deepcopy(rows)
            modified[("asset:0",dates[31])]["twd_total_return_proxy"]=.99
            modified[("asset:0",dates[31])]["market_beta_52w"]=99.
            self.assertEqual(match,risk_pair(mode,model,base,modified,dates,30))
        rows[("asset:0",dates[30])]["twd_total_return_proxy"]=None
        self.assertIsNone(risk_pair("VOLATILITY",model,base,rows,dates,30))

    def test_cash_and_actual_turnover_constraints(self):
        from econometrics_risk_economic import cash_rebalance,constrained_target,CASH,CAP,TURNOVER_CAP,COST
        old={CASH:1.}
        target,lam=constrained_target({"a":.5,"b":.5},old,1.,True)
        self.assertEqual(lam,1.)
        self.assertAlmostEqual(target[CASH],.7)
        new,buy,sell,fee=cash_rebalance(old,1.,target)
        self.assertAlmostEqual(sum(new.values())+fee,1.)
        self.assertAlmostEqual(fee,COST*(buy+sell))
        wealth=sum(new.values())
        target,lam=constrained_target({"c":.5,"d":.5},new,wealth,False)
        self.assertIsNotNone(target)
        after,buy,sell,fee=cash_rebalance(new,wealth,target)
        self.assertLessEqual(max(buy,sell),TURNOVER_CAP+1e-10)
        self.assertTrue(all(v<=CAP+1e-10 for k,v in target.items() if k!=CASH))
        self.assertAlmostEqual(sum(after.values())+fee,wealth)
        self.assertLess(lam,1.)
        repaired,_=constrained_target({"a":.5,"c":.5},{"a":.151,"b":.149,CASH:.7},1.,False)
        self.assertIsNotNone(repaired)
        self.assertLessEqual(repaired["a"],CAP+1e-10)
        blocked,_=constrained_target({"a":1.},{"a":.8,CASH:.2},1.,False)
        self.assertIsNone(blocked)

    def test_paired_paths_and_common_gap(self):
        from econometrics_risk_economic import pair_path
        from econometrics_economic_extensions import inputs,schedule
        panel,oos=EconomicExtensionsTests().fixture()
        dates,rows,_,origins=inputs(panel,oos)
        plans=schedule(dates,origins[26:],1,1,25)
        for mode in ("VOLATILITY","BETA","CONSTRAINED"):
            pair=pair_path(dates,rows,plans,"POOLED_OLS",mode)
            self.assertEqual(pair["status"],"RESEARCH_ONLY",pair["reason"])
            self.assertEqual(pair["completed_blocks"],26)
            a,b=pair["models"]
            self.assertAlmostEqual(pair["excess"],a["net_return"]-b["net_return"])
            self.assertEqual([r["date"] for r in a["path"]],[r["date"] for r in b["path"]])
            for m in (a,b):
                self.assertAlmostEqual(np.prod([1+r["return"] for r in m["path"]])-1,m["net_return"])
            self.assertEqual(pair["risk"][1]["tracking_error"],0.)
        bad=copy.deepcopy(rows)
        aid=next(iter(plans[0]["targets"]["POOLED_OLS"]))
        bad[(aid,dates[plans[0]["entry_i"]+1])]["twd_total_return_proxy"]=None
        result=pair_path(dates,bad,plans,"POOLED_OLS","VOLATILITY")
        self.assertEqual(result["reason"],"MISSING_COMMON_HOLDING_RETURN")
        self.assertEqual(result["models"],[])

    def test_report_and_regime_coverage(self):
        from econometrics_panel_oos import build_panel_oos
        from econometrics_risk_economic import build_risk_economic,validate_risk_economic
        panel,cross=PanelOOSTests().fixture()
        with patch("econometrics_panel_oos.validate_panel"):
            oos=build_panel_oos(panel,cross)
        out=build_risk_economic(panel,cross,oos)
        self.assertTrue(validate_risk_economic(json.loads(json.dumps(out,allow_nan=False)),panel,cross,oos))
        self.assertEqual([s["origins"] for s in out["regime"]["scopes"]],[52,104])
        for scope in out["regime"]["scopes"]:
            for h in scope["horizons"]:
                self.assertEqual(sum(g["scheduled_blocks"] for g in h["groups"]),(scope["origins"]+h["weeks"]-1)//h["weeks"])
                for g in h["groups"]:
                    if g["status"]=="RESEARCH_ONLY":self.assertGreaterEqual(g["matched_blocks"],12)
                    else:self.assertEqual(g["models"],[])
        self.assertFalse(out["execution_permission"])
        bad=copy.deepcopy(out);bad["settings"]["cash_return"]=.01
        with self.assertRaises(ValueError):validate_risk_economic(bad,panel,cross,oos)



class JointProspectiveTests(unittest.TestCase):
    def test_joint_risk_uses_origin_data_and_checks_actual_trades(self):
        from econometrics_joint_risk import joint_controller,eligible_origins
        from econometrics_risk_economic import CASH,cash_rebalance
        from econometrics_economic_extensions import inputs
        panel,oos=EconomicExtensionsTests().fixture()
        dates,rows,_,origins=inputs(panel,oos)
        desired=({"asset:0":.5,"asset:1":.5},{f"asset:{i}":1/12 for i in range(12)})
        held={"MODEL":{CASH:1.},"EQUAL_WEIGHT":{CASH:1.}}
        wealth={"MODEL":1.,"EQUAL_WEIGHT":1.}
        first=joint_controller(desired,held,wealth,rows,dates,30,True)
        self.assertEqual(first["reason"],"OK")
        modified=copy.deepcopy(rows)
        modified[("asset:0",dates[31])]["market_beta_52w"]=99.
        modified[("asset:0",dates[31])]["twd_total_return_proxy"]=.9
        self.assertEqual(first,joint_controller(desired,held,wealth,modified,dates,30,True))
        for name,target in zip(held,first["targets"]):
            held[name],_,_,_=cash_rebalance(held[name],1.,target)
            wealth[name]=sum(held[name].values())
        second=joint_controller(desired,held,wealth,rows,dates,30,False)
        self.assertEqual(second["reason"],"OK")
        for name,target in zip(held,second["targets"]):
            _,buy,sell,_=cash_rebalance(held[name],wealth[name],target)
            self.assertLessEqual(max(buy,sell),.10+1e-10)
            self.assertLessEqual(max(v for a,v in target.items() if a!=CASH),.15+1e-10)
            info=second["audit"]["legs"][name]
            self.assertLessEqual(info["estimated_volatility"],second["audit"]["volatility_cap"]+1e-10)
            self.assertLessEqual(info["estimated_beta"],second["audit"]["beta_cap"]+1e-10)
        rows[("asset:0",dates[30])]["market_beta_52w"]=None
        allowed,audit=eligible_origins(dates,rows,[origins[30]])
        self.assertEqual(len(allowed[0]["rows"]),11)
        self.assertEqual(audit[0]["excluded"],[{"asset_id":"asset:0","reason":"MISSING_52W_BETA"}])
        blocked=joint_controller(desired,held,wealth,rows,dates,30,False)
        self.assertIsNone(blocked["targets"])

    def test_frozen_scores_require_future_archives_without_backfill(self):
        from econometrics_prospective import blank,scores,validate_status,digest
        from econometrics_panel_oos import MODELS
        dates=pd.date_range("2026-12-05",periods=40,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        freeze={"first_origin":dates[0]}
        records=[{"origin":d,"freeze":freeze,"rows":[{"asset_id":str(i),"weekly_return":.01,
                   "predictions":[[0.,0.,0.],[.02,.04,.12],[.01,.04,.12],[.02,.04,.12],[.02,.04,.12]]}
                   for i in range(12)]} for d in dates]
        self.assertTrue(validate_status(blank()))
        self.assertEqual([x["scored_origins"] for x in scores(records[:1])],[0,0,0])
        scored=scores(records)
        self.assertEqual([x["scored_origins"] for x in scored],[39,36,28])
        self.assertAlmostEqual(scored[0]["models"][2]["rmse"],0.)
        self.assertAlmostEqual(scored[0]["models"][2]["oos_r2"],1.)
        gap=scores(records[:20]+records[21:])
        self.assertEqual(gap[0]["scored_origins"],37)
        value=blank("ARCHIVED")
        value.update(first_origin=dates[0],last_origin=dates[-1],archived_weeks=40,signal_weeks=40,
                     freeze_sha256=digest(freeze),scores=scored)
        self.assertTrue(validate_status(value))
        value["scores"][0]["scored_origins"]=41
        with self.assertRaises(ValueError):validate_status(value)



class RepairDiagnosticsTests(unittest.TestCase):
    def test_beta_filter_before_sort_and_no_future_label_selection(self):
        from econometrics_repair_diagnostics import beta_eligibility,beta_revalidation
        from econometrics_economic_extensions import inputs
        panel,oos=EconomicExtensionsTests().fixture()
        dates,rows,_,origins=inputs(panel,oos)
        rows[("asset:0",dates[0])]["market_beta_52w"]=None
        rows[("asset:1",dates[0])]["market_beta_52w"]=-.1
        eligible,audit=beta_eligibility(dates,rows,origins)
        self.assertEqual(audit[0]["eligible"],11)
        self.assertEqual(audit[0]["excluded"],[{"asset_id":"asset:0","reason":"MISSING_52W_BETA"}])
        self.assertIn("asset:1",[r["asset_id"] for r in eligible[0]["rows"]])
        changed=copy.deepcopy(origins)
        for row in changed[0]["rows"]:row["actual"]=[None]*3
        self.assertEqual(beta_eligibility(dates,rows,changed)[1],audit)
        out,coverage=beta_revalidation(panel,oos)
        self.assertEqual([h["weeks"] for h in out["horizons"]],[1,4,12])
        self.assertTrue(all(p["status"]=="RESEARCH_ONLY" for h in out["horizons"] for p in h["pairs"]))
        self.assertEqual(coverage["excluded_reason_counts"],{})

    def test_covariance_distinguishes_realized_gap_and_propagation(self):
        from econometrics_repair_diagnostics import covariance_audit
        from econometrics_advanced_volatility import NAMES
        dates=["2025-01-04","2025-01-11","2025-01-18"]
        cov={"asset_ids":["a","b"],"correlation":[[1.,0.],[0.,1.]],"weights":[.5,.5],
             "status":"INCOMPLETE","reason":None,"candidates":[{"name":n,"status":"INCOMPLETE","valid_targets":1} for n in NAMES]}
        advanced={"covariance":cov,"target_dates":dates,"rows":[
            {"asset_id":a,"candidates":[{"initial_fit":None,"variance_pp2":[1.,1.,None] if a=="a" else [1.,1.,1.]} for n in NAMES]} for a in ("a","b")]}
        with patch("econometrics_repair_diagnostics.grid_series",return_value=iter([({"asset_id":"a"},[.01,None,.02]),({"asset_id":"b"},[.01,.01,.01])])):
            out=covariance_audit({"timestamps":dates},{},advanced)
        self.assertEqual(out["original_status"],"INCOMPLETE")
        for c in out["candidates"]:
            self.assertEqual(c["valid_targets"],1)
            self.assertEqual(c["reason_counts"],{"MISSING_REALIZED_TARGET_WEEK":1,"PRIOR_RETURN_GAP":1})
            self.assertEqual(c["first_failed_target"],dates[1])
            self.assertEqual(c["failed_targets"][1]["missing_variance"],[{"asset_id":"a","reason":"PRIOR_RETURN_GAP"}])

class HistoricalResearchTests(unittest.TestCase):
    def test_extended_history_separate_and_uncertified(self):
        from econometrics_historical_research import extended_history,validate_history,daily_nav
        f=EconometricsPanelTests().fixture()
        dates,nav,market,tx,captured,cfg,bmarket=f
        old=EconometricsPanelTests().make(f)
        old_copy=copy.deepcopy(old)
        result=extended_history(old,nav,tx,cfg,captured,(market,bmarket,tx))
        self.assertIsNotNone(result["panel"])
        self.assertEqual(len(result["panel"]["timestamps"]),521)
        self.assertEqual(old,old_copy)
        self.assertEqual(pit_training_rows(result["panel"],result["panel"]["observed_at"]),[])
        daily=daily_nav(nav,tx,tx,market)
        self.assertTrue(validate_history(result,daily,old))
        forged=copy.deepcopy(result);forged["coverage"][0]["earlier_total_returns"]+=1
        with self.assertRaises(ValueError):validate_history(forged,daily,old)
    def test_daily_anchor_external_flow_gap_and_no_reanchor(self):
        from econometrics_historical_research import daily_nav,extended_history,validate_history
        d=list(pd.date_range("2026-01-01",periods=6))
        nav={d[0]:1000.,d[3]:1900.,d[5]:1200.}
        tx=[{"date":d[0],"type":"buy","ticker":"A","qty":2.,"flow":-200.},
            {"date":d[1],"type":"deposit","ticker":"","qty":0.,"flow":100.}]
        market={"assets":{"A":{"splits":[]}},"fx":None}
        prices={d[0]:100.,d[1]:110.,d[3]:120.,d[4]:125.,d[5]:130.}
        def fake_mark(t,m,fx,date):
            if date not in prices:raise ValueError("MISSING")
            return prices[date]
        with patch("econometrics_historical_research.mark",side_effect=fake_mark):
            result=daily_nav(nav,tx,tx,market)
        rows=result["rows"]
        self.assertEqual(result["anchor_date"],"2026-01-01")
        self.assertAlmostEqual(rows[1]["daily_return_eod_flow_proxy"],.02)
        self.assertIsNone(rows[2]["reconstructed_nav_twd"])
        self.assertIsNone(rows[3]["daily_return_eod_flow_proxy"])
        self.assertAlmostEqual(rows[3]["recorded_difference_twd"],-760.)
        self.assertAlmostEqual(rows[5]["reconstructed_nav_twd"],1160.)
        self.assertEqual(result["independent_recorded_comparisons"],2)
        canonical={"nav_as_of":"2026-01-06"}
        self.assertTrue(validate_history(extended_history(canonical,nav,tx,{},{}),result,canonical))
        forged=copy.deepcopy(result);forged["rows"][3]["daily_return_eod_flow_proxy"]=0.0
        with self.assertRaises(ValueError):validate_history(extended_history(canonical,nav,tx,{},{}),forged,canonical)

class HistoricalAuditTests(unittest.TestCase):
    def test_vintage_bp_decomposition_and_gap(self):
        from econometrics_history_audits import vintage_audit
        columns=["asset_id","timestamp","twd_total_return_proxy","local_total_return_proxy","fx_return","local_price_return","price_date","fx_date"]
        dates=["2026-01-03","2026-01-10","2026-01-17"]
        a={"columns":columns,"timestamps":dates,"assets":[{"asset_id":"a","ticker":"A","kind":"asset"}],
           "rows":[["a",d,.02,.02,0.,.02,d,d] for d in dates]}
        b=copy.deepcopy(a)
        b["rows"][0][2:6]=[(1.021*1.002)-1,.021,.002,.0205]
        b["rows"][1][2]=None
        r=vintage_audit(a,{"panel":b})["series"][0]
        self.assertEqual(r["twd_or_series_difference"]["n"],2)
        self.assertEqual(r["twd_or_series_difference"]["exceedance_counts"],{"1":1,"5":1,"10":1})
        self.assertAlmostEqual(r["twd_or_series_difference"]["max_abs_bp"],30.42)
        self.assertAlmostEqual(r["max_decomposition_error_bp"],0.,places=9)
        self.assertEqual(r["canonical_only"],1)
        self.assertIsNone(r["cumulative"])
    def test_cash_blocked_snapshot_and_first_negative_event(self):
        from econometrics_historical_research import daily_nav
        from econometrics_history_audits import cash_evidence,cash_audit
        d=list(pd.date_range("2026-01-01",periods=4))
        nav={d[0]:100.,d[2]:110.,d[3]:125.}
        tx=[{"date":d[0],"type":"deposit","ticker":"","qty":0.,"flow":100.},
            {"date":d[1],"type":"buy","ticker":"A","category":"台股","qty":2.,"flow":-150.},
            {"date":d[3],"type":"deposit","ticker":"","qty":0.,"flow":80.}]
        market={"assets":{"A":{"splits":[],"currency":"TWD"}},"fx":None}
        with patch("econometrics_historical_research.mark",return_value=50.):
            daily=daily_nav(nav,tx,tx,market)
        audit=cash_audit(daily,cash_evidence(tx,market,{}))
        self.assertEqual(audit["negative_cash_days"],2)
        self.assertEqual(audit["first_negative_event"]["date"],"2026-01-02")
        self.assertAlmostEqual(audit["max_deficit_twd"],50.)
        self.assertEqual(audit["currency_status_counts"],{"MATCH":1})
        self.assertEqual(audit["nonanchor_snapshot_comparisons"],2)
        self.assertAlmostEqual(audit["snapshot_checks"][1]["cash_residual_twd"],60.)
        self.assertIsNone(daily["rows"][2]["reconstructed_nav_twd"])
        self.assertEqual(audit["max_ledger_bridge_error_twd"],0.)

class ExtendedCovCashTests(unittest.TestCase):
    def test_fixed_origins_and_original_cohort_block(self):
        from econometrics_extended_cov_cash import extended_covariance
        from econometrics_advanced_volatility import failed
        dates=[str(d.date()) for d in pd.date_range("2016-01-02",periods=521,freq="W-SAT")]
        assets=[{"asset_id":k,"kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID"} for k in ("a","b","new")]
        p={"timestamps":dates,"columns":["asset_id","timestamp","twd_total_return_proxy"],"assets":assets,"rows":[]}
        for j,k in enumerate(("a","b","new")):
            p["rows"] += [[k,d,None if i==0 or (k=="new" and i<300) else .01*np.sin(i*(.2+j*.13))] for i,d in enumerate(dates)]
        advanced={"target_dates":dates[-104:],"covariance":{"status":"INCOMPLETE","asset_ids":["a","b","missing"],"reason":None,"candidates":[]}}
        with patch("econometrics_advanced_volatility.fit_initial",return_value=failed("TEST_FAILURE")):
            result=extended_covariance({"panel":p},advanced)
        early,mid,matched=result["experiments"]
        self.assertEqual(early["eligible_asset_ids"],["a","b"])
        self.assertEqual(early["scheduled_targets"],416)
        self.assertEqual(mid["eligible_asset_ids"],["a","b"])
        self.assertEqual(matched["reason"],"ORIGINAL_COHORT_NOT_FULLY_ELIGIBLE")
        self.assertEqual(early["candidates"][0]["valid_targets"],416)
        self.assertEqual(early["candidates"][2]["valid_targets"],0)
        self.assertEqual(result,extended_covariance({"panel":p},advanced,result))

    def test_cash_episodes_and_floor_identity(self):
        from econometrics_historical_research import daily_nav
        from econometrics_history_audits import cash_evidence,cash_audit
        from econometrics_extended_cov_cash import cash_root_audit
        d=list(pd.date_range("2026-01-01",periods=5))
        nav={d[0]:100.,d[2]:110.,d[4]:120.}
        tx=[{"date":d[0],"type":"deposit","ticker":"","qty":0.,"flow":100.},
            {"date":d[1],"type":"buy","ticker":"A","category":"台股","qty":2.,"flow":-150.},
            {"date":d[3],"type":"deposit","ticker":"","qty":0.,"flow":80.},
            {"date":d[4],"type":"withdraw","ticker":"","qty":0.,"flow":-40.}]
        market={"assets":{"A":{"splits":[],"currency":"TWD"}},"fx":None}
        with patch("econometrics_historical_research.mark",return_value=50.):
            daily=daily_nav(nav,tx,tx,market)
        cash=cash_audit(daily,cash_evidence(tx,market,{}))
        result=cash_root_audit(cash,[])
        self.assertEqual(len(result["negative_cash_episodes"]),2)
        self.assertEqual(result["negative_cash_episodes"][0]["recovered_on"],"2026-01-04")
        self.assertEqual(result["negative_cash_episodes"][1]["recovered_on"],None)
        self.assertEqual(result["zero_offset_negative_days"],3)
        self.assertEqual(result["zero_offset_max_deficit_twd"],50.)
        self.assertAlmostEqual(result["largest_residuals"][0]["counterfactual_identity_error_twd"],0.)
        self.assertFalse(result["root_cause_verified"])

class CovarianceNAVFollowupTests(unittest.TestCase):
    def test_rolling_recovers_after_gap_without_imputation(self):
        from econometrics_rolling_covariance import rolling_covariance,gap_audit,persistence_audit
        dates=[str(d.date()) for d in pd.date_range("2016-01-02",periods=240,freq="W-SAT")]
        assets=[{"asset_id":k,"kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID"} for k in ("a","b")]
        p={"timestamps":dates,"columns":["asset_id","timestamp","twd_total_return_proxy"],"assets":assets,"rows":[]}
        for j,k in enumerate(("a","b")):
            p["rows"] += [[k,d,None if i==0 or (k=="a" and i==110) else .01*np.sin(i*(.2+j*.13))] for i,d in enumerate(dates)]
        x={"name":"EARLIEST","target_start":dates[105],"eligible_asset_ids":["a","b"],"scheduled_targets":135,"reason":None}
        h={"panel":p};reval={"experiments":[x]}
        g=gap_audit(h,reval,[])
        self.assertEqual(g["experiments"][0]["missing_weeks"],1)
        r=rolling_covariance(h,reval)
        c=r["experiments"][0]["candidates"][0]
        self.assertEqual(c["first_failure"],dates[110])
        self.assertEqual(c["first_recovered"],dates[215])
        self.assertIsNone(c["metrics"])
        self.assertEqual(r,rolling_covariance(h,reval,r))
        self.assertEqual(persistence_audit(r)["status"],"INSUFFICIENT_DATA")

    def test_rejected_boundary_fit_never_admitted(self):
        from econometrics_rolling_covariance import _validate_fit,_record
        p={"omega":.01,"alpha[1]":.1,"beta[1]":.9}
        _validate_fit(_record("NONSTATIONARY_VARIANCE",p,0),"GARCH_NORMAL")
        with self.assertRaises(ValueError):_validate_fit(_record("NONSTATIONARY_VARIANCE",p,0,1.),"GARCH_NORMAL")

    def test_nav_bases_precision_and_cutoff(self):
        from econometrics_historical_research import daily_nav
        from econometrics_history_audits import cash_evidence,cash_audit
        from econometrics_nav_followups import cutoff_reconciliation,precision_audit,dual_basis
        d=list(pd.date_range("2026-01-01",periods=3))
        nav={d[0]:100.,d[1]:100.,d[2]:100.}
        tx=[{"date":d[0],"type":"deposit","ticker":"","qty":0.,"flow":100.},
            {"date":d[1],"type":"buy","ticker":"A","category":"台股","qty":2.,"flow":-100.15},
            {"date":d[2],"type":"withdraw","ticker":"","qty":0.,"flow":-2.}]
        market={"assets":{"A":{"splits":[],"currency":"TWD"}},"fx":None}
        with patch("econometrics_historical_research.mark",return_value=50.):
            daily=daily_nav(nav,tx,tx,market)
        cash=cash_audit(daily,cash_evidence(tx,market,{}))
        p=precision_audit(cash)
        self.assertEqual(p["counts"],{"NONNEGATIVE":1,"MICRO_NEGATIVE":1,"MATERIAL_NEGATIVE":1})
        b=dual_basis(daily)
        self.assertAlmostEqual(b["rows"][1]["nav_by_basis_twd"]["RAW_SIGNED"],99.85)
        self.assertIsNone(b["rows"][1]["nav_by_basis_twd"]["ANCHOR_STRICT"])
        self.assertEqual(b["rows"][1]["nav_by_basis_twd"]["RAW_FLOOR"],100.)
        c=cutoff_reconciliation(daily,cash)
        self.assertEqual(c["matched_snapshots"],2)
        self.assertAlmostEqual(c["rows"][1]["cutoff_identity_error_twd"],0.)

class HybridScoreOverlapTests(unittest.TestCase):
    def test_hybrid_and_shrinkage_same_cohort(self):
        from econometrics_covariance_extensions import covariance_extensions
        dates=[str(d.date()) for d in pd.date_range("2020-01-04",periods=140,freq="W-SAT")]
        assets=[{"asset_id":k,"kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID"} for k in ("a","b")]
        p={"timestamps":dates,"columns":["asset_id","timestamp","twd_total_return_proxy"],"assets":assets,"rows":[]}
        for j,k in enumerate(("a","b")):
            p["rows"] += [[k,d,.01*np.sin(i*(.21+j*.17))] for i,d in enumerate(dates)]
        folds=[{"date":dates[i],"realized_pp2":1.,"fit_records":{"GARCH_NORMAL":{"a":{"variance_pp2":None},"b":{"variance_pp2":.5}},"GARCH_T":{"a":{"variance_pp2":.4},"b":{"variance_pp2":.5}}}} for i in range(104,140)]
        r={"experiments":[{"name":"ORIGINAL_MATCH","asset_ids":["a","b"],"scheduled_targets":36,"folds":folds}]}
        h,s=covariance_extensions({"panel":p},r)
        x=h["experiments"][0]
        self.assertEqual(x["fallback_asset_weeks"]["HYBRID_NORMAL_EWMA"],36)
        self.assertEqual(len(x["primary"]["common_dates"]),36)
        self.assertEqual(len(x["all_models"]["common_dates"]),0)
        self.assertIsNone(x["folds"][0]["predictions"]["GARCH_NORMAL"])
        self.assertIsNotNone(x["folds"][0]["predictions"]["HYBRID_NORMAL_EWMA"])
        self.assertEqual(len(s["experiments"][0]["comparison"]["common_dates"]),36)
        self.assertEqual(x["folds"][0]["predictions"]["EWMA"],s["experiments"][0]["folds"][0]["predictions"]["EWMA_SHRINK_0"])

    def test_existing_alpha_no_future_availability_or_repeated_score(self):
        from econometrics_existing_alpha_overlap import alpha_validation
        dates=[str(d.date()) for d in pd.date_range("2026-01-03",periods=18,freq="W-SAT")]
        assets=[{"asset_id":str(i),"ticker":"T"+str(i),"kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID"} for i in range(10)]
        cols=["asset_id","timestamp","decision_at","momentum_3m","twd_total_return_proxy"]
        p={"timestamps":dates,"columns":cols,"assets":assets,"rows":[[a["asset_id"],d,d+"T23:59:59+08:00",float(i),.001*i] for d in dates for i,a in enumerate(assets)]}
        rows=[{"ticker":a["ticker"],"score":i/2,"feature_status":"price_return_features_available"} for i,a in enumerate(assets)]
        stamp=dates[1]+"T16:00:00+00:00" # after Taiwan Saturday decision
        ev={"status":"AVAILABLE","shallow":False,"revisions":[{"commit":"a","sha256":"x","generated_at":stamp,"commit_at":stamp,"available_at":stamp,"rows":rows}]}
        r=alpha_validation(p,ev)
        self.assertEqual(len(r["origins"]),1)
        self.assertEqual(r["origins"][0]["date"],dates[2])
        self.assertEqual(r["origins"][0]["entry_date"],dates[3])
        self.assertAlmostEqual(r["origins"][0]["metrics"]["1"]["rank_ic"],1.)
        self.assertEqual(r["status"],"INSUFFICIENT_DATA")
        self.assertEqual(r["horizons"][0]["origins"],1)

    def test_overlap_identity_and_no_future_holdings(self):
        from econometrics_existing_alpha_overlap import _security_key,_overlap,overlap_regression
        self.assertEqual(_security_key({"id_type":"ISIN","id":"US0378331005"}),_security_key({"id_type":"CUSIP","id":"037833100"}))
        self.assertIsNone(_security_key({"id_type":"TICKER","id":"AAPL"}))
        self.assertAlmostEqual(_overlap({"x":.3,"y":.2},{"x":.1,"z":.4}),.1)
        dates=[str(d.date()) for d in pd.date_range("2026-01-03",periods=8,freq="W-SAT")]
        assets=[{"asset_id":"a","ticker":"ETF","kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID"}]
        cols=["asset_id","timestamp","decision_at","momentum_1m","momentum_3m","realized_vol_annual_26w","twd_total_return_proxy"]
        p={"timestamps":dates,"columns":cols,"assets":assets,"rows":[["a",d,d+"T23:59:59+08:00",.1,.2,.3,.01] for d in dates]}
        ev={"snapshots":[{"ticker":"ETF","as_of":dates[1],"available_at":dates[1]+"T16:00:00+00:00","source_quality":"OFFICIAL_MONTHLY","snapshot_sha256":"x","weights":{"x":.95}}],"rejected_counts":{}}
        r=overlap_regression(p,ev)
        self.assertEqual(r["origins"][0]["date"],dates[2])
        self.assertEqual(r["origins"][0]["fits"]["1"]["reason"],"INSUFFICIENT_ETFS")
        self.assertEqual(r["status"],"INSUFFICIENT_DATA")

class ProspectiveEconomicPerf6Tests(unittest.TestCase):
    def archive(self,n=50):
        from econometrics_prospective_economic import dateplus
        from econometrics_prospective import PROTOCOL,digest
        from econometrics_panel import decision
        f={"protocol":PROTOCOL,"first_origin":"2026-12-12","eligible":[str(i) for i in range(12)]}
        return {"freeze":f,"freeze_sha256":digest(f),"weeks":[{"origin":d,"observed_at":(decision(d)+pd.Timedelta(hours=1)).isoformat(),"rows":[{"asset_id":a,"weekly_return":.002*(int(a)+1),"predictions":[[0.,0.,0.],[.01,.04,.12],[0.,int(a)*.001,0.],[0.,-int(a)*.001,0.],[0.,int(a)*.002,0.]]} for a in f["eligible"]]} for d in [dateplus(f["first_origin"],k) for k in range(n)]]}

    def test_prospective_costs_delay_and_full_path(self):
        from econometrics_prospective_economic import evaluate
        e=self.archive()
        r=evaluate(e,"ARCHIVED")
        self.assertEqual(r["completed_blocks"],12)
        self.assertEqual(r["status"],"RESEARCH_ONLY")
        self.assertEqual(r["metrics_basis"],"FULL_PATH_LIQUIDATED")
        self.assertEqual(r["blocks"][0]["entry"],"2026-12-19")
        self.assertEqual(r["paths"]["POOLED_OLS"][0]["date"],"2026-12-26")
        self.assertEqual(r["trades"]["EQUAL_WEIGHT"][-1]["kind"],"LIQUIDATE")
        for m in r["metrics"]:
            self.assertLess(m["net_return"],m["gross_return"])
            self.assertGreater(m["fees_per_initial_capital"],0.)
        self.assertEqual(evaluate(self.archive(10),"ARCHIVED")["metrics"],[])
        self.assertEqual(evaluate(self.archive(26),"ARCHIVED")["metrics_basis"],"PROVISIONAL_OPEN_POSITIONS")
        e["weeks"][5]["rows"][0]["weekly_return"]=None
        blocked=evaluate(e,"ARCHIVED")
        self.assertEqual(blocked["status"],"BLOCKED")
        self.assertEqual(blocked["metrics"],[])
        self.assertEqual(blocked["completed_blocks"],0)

    def test_prospective_weights_ignore_future_and_share_ties(self):
        from econometrics_prospective_economic import evaluate,_target
        e=self.archive(10);r=evaluate(e,"ARCHIVED")
        e["weeks"][2]["rows"][0]["weekly_return"]=.8
        self.assertEqual(r["blocks"][0]["targets"],evaluate(e,"ARCHIVED")["blocks"][0]["targets"])
        self.assertEqual(_target({"a":1.,"b":1.,"c":1.,"d":0.}),{"a":1/3,"b":1/3,"c":1/3})

    def test_rolling_success_cache_and_replay(self):
        from econometrics_rolling_perf import Planner,key
        from econometrics_runtime import session
        from econometrics_rolling_covariance import boundary_fit
        train=np.sin(np.arange(104)*.73)+.4*np.cos(np.arange(104)*.19)
        from econometrics_rolling_perf import verify_success
        result=boundary_fit(train,"GARCH_NORMAL")
        if result["reason"] is None:
            self.assertTrue(verify_success(train,"GARCH_NORMAL",result))
            forged=copy.deepcopy(result);forged["variance_pp2"]*=2
            self.assertFalse(verify_success(train,"GARCH_NORMAL",forged))
        with session(workers=1) as rt:
            p=Planner({"panel":None},{"experiments":[]})
            from unittest.mock import patch
            with patch("econometrics_rolling_covariance.boundary_fit",return_value={"reason":None,"params":{"omega":.2,"alpha[1]":.1,"beta[1]":.7},"convergence_flag":0,"variance_pp2":.8}) as fit:
                a=p.fit(("a","GARCH_NORMAL","x"),train)
                self.assertEqual(a,p.fit(("b","GARCH_NORMAL","y"),train))
                self.assertEqual(fit.call_count,1)
                p.fit(("c","GARCH_NORMAL","x"),train+.001)
                self.assertEqual(fit.call_count,2)

class LifecycleShadowTests(unittest.TestCase):
    def fixture(self):
        from econometrics_prospective_economic import blank
        from econometrics_shadow_optimizer import RETURN_NAMES
        dates=pd.date_range("2024-01-06",periods=104,freq="W-SAT").strftime("%Y-%m-%d").tolist()
        ids=[str(i) for i in range(10)]
        cols=["asset_id","timestamp","twd_total_return_proxy"]
        assets=[{"asset_id":a,"ticker":"T"+a,"kind":"asset","bucket":"global_equity","identity_status":"VERIFIED_PROVIDER_ID","fund":False} for a in ids]
        rows=[[a,d,.01*np.sin((int(a)+1)*i*.15)+.002*int(a)] for a in ids for i,d in enumerate(dates)]
        p={"timestamps":dates,"columns":cols,"assets":assets,"rows":rows,"observed_at":"2026-12-06T00:00:00+00:00"}
        return {"panel":p,"prospective_economic":blank(),"prospective":{"freeze_sha256":None,"scores":[]},
                "hybrid_covariance":{"version":"1.3.7.6","experiments":[]},"shrinkage_covariance":{"version":"1.3.7.7","experiments":[]},
                "runtime_reuse":{"source_signature":"a"*64},"governance":{"blocking_reasons":["HISTORICAL_MARKET_VINTAGE_UNVERIFIED"],"historical_pit_training_rows":0}}

    def test_shadow_constraints_and_common_risk_scoring(self):
        from econometrics_shadow_optimizer import build_shadow,inputs
        report=self.fixture();m,z=inputs(report)
        ids=m["asset_ids"]
        rejected={"reason":"NOT_CONVERGED","params":None,"convergence_flag":1,"variance_pp2":None}
        fits={n:{a:rejected for a in ids} for n in ("GARCH_NORMAL","GARCH_T")}
        result=build_shadow(report,fits)
        self.assertEqual(len(result["risk_matrices"]),4)
        self.assertEqual(len(result["portfolios"]),5)
        self.assertEqual(result["inputs"]["return_vectors"],{})
        self.assertEqual(result["fallback_assets"]["HYBRID_NORMAL_EWMA"],ids)
        for row in result["portfolios"]:
            self.assertEqual(row["status"],"SHADOW_ONLY")
            self.assertAlmostEqual(sum(row["weights"]),1.)
            self.assertLessEqual(max(row["weights"]),.15+1e-9)
            self.assertLessEqual(row["one_way_turnover"],.10+1e-8)
            self.assertEqual(len(row["volatility_4w_by_risk_model"]),4)

    def test_lifecycle_gate_review_and_rollback(self):
        from econometrics_lifecycle import initial,build,validate,DEFAULT
        r=self.fixture();x=initial(r)
        self.assertEqual(len(x["registry"]),7)
        self.assertTrue(all(g["status"]=="BLOCKED" and not g["production_permission"] for g in x["promotion_gate"]))
        self.assertTrue(validate(x,r))
        p=copy.deepcopy(DEFAULT);p["review_request"]={"model":"EWMA","evidence_sha256":x["registry"][1]["evidence_sha256"],"action":"REQUEST_REVIEW","reason":"test"}
        p["shadow_enabled"]=False
        y=build(r,p,{"optimizer":None,"expected_return":None},run_shadow=True)
        self.assertEqual(y["review"]["status"],"REVIEW_BLOCKED")
        self.assertEqual(y["phases"]["1.6.3"],"DISABLED")
        self.assertFalse(y["review"]["production_approved"])
        self.assertTrue(validate(y,r))
        y["promotion_gate"][0]["production_permission"]=True
        with self.assertRaises(ValueError):validate(y,r)

    def test_shadow_optimizer_return_and_cost(self):
        from econometrics_shadow_optimizer import solve
        w0=np.full(10,.1);cov=np.eye(10)*.01;mu=np.linspace(-.02,.02,10)
        w=solve(cov,mu,w0)
        self.assertIsNotNone(w)
        self.assertAlmostEqual(sum(w),1.)
        self.assertLessEqual(max(w),.15+1e-9)
        self.assertLessEqual(np.abs(w-w0).sum()/2,.10+1e-8)
        self.assertGreaterEqual(w@mu,w0@mu)

class ShadowFollowupTests(unittest.TestCase):
    def test_certificate_and_invalid_covariance(self):
        from econometrics_shadow_solver import solve_diagnostic,GAP_TOL
        w0=np.full(10,.1);cov=np.eye(10)*.01;mu=np.linspace(-.02,.02,10)
        w,d=solve_diagnostic(cov,mu,w0)
        self.assertIsNotNone(w)
        self.assertEqual(d["status"],"CERTIFIED")
        self.assertLessEqual(d["attempts"][-1]["linearized_gap"],GAP_TOL)
        self.assertLessEqual(np.abs(w-w0).sum()/2,.10+1e-8)
        w,d=solve_diagnostic(-cov,mu,w0)
        self.assertIsNone(w);self.assertEqual(d["reason"],"NON_PSD")

    def test_solver_flag_is_not_sufficient_and_split_recovery(self):
        from econometrics_shadow_solver import solve_diagnostic
        from scipy.optimize import OptimizeResult,minimize as real_minimize
        w0=np.full(10,.1);cov=np.eye(10)*.01;mu=np.linspace(-.02,.02,10)
        calls=[]
        def fake(*args,**kwargs):
            calls.append(1)
            if len(calls)==1:return OptimizeResult(x=np.r_[w0,np.zeros(10)],success=True,status=0,nit=1)
            return real_minimize(*args,**kwargs)
        with patch("econometrics_shadow_solver.minimize",side_effect=fake):
            w,d=solve_diagnostic(cov,mu,w0)
        self.assertIsNotNone(w)
        self.assertEqual(d["attempts"][0]["reason"],"OPTIMALITY_GAP")
        self.assertEqual(d["selected"],"BUY_SELL_SPLIT_SLSQP")

    def test_capture_comparator_never_relabels_stale_legacy(self):
        from econometrics_shadow_followups import synchronization
        from econometrics_panel import decision
        r=LifecycleShadowTests().fixture()
        d=r["panel"]["timestamps"][-1];stamp=(decision(d)-pd.Timedelta(hours=1)).isoformat()
        r["panel"]["columns"]+=["historical_weight","weight_available_at","captured_native_price","captured_price_available_at"]
        for row in r["panel"]["rows"]:row.extend([.06,stamp,10.,stamp] if row[1]==d else [None]*4)
        ids=[str(i) for i in range(10)]
        shadow={"inputs":{"asset_ids":ids,"return_vectors":{}},"risk_matrices":{"EWMA":(np.eye(10)*.01).tolist()},
                "portfolios":[{"name":"EQUAL_WEIGHT","weights":[.1]*10}]}
        ref={"optimizer":{"sample_end":str((pd.Timestamp(d)-pd.Timedelta(days=9)).date()),"timestamp":stamp,"snapshot_id":"old"}}
        comp={"status":"BLOCKED","reason":"STALE_OR_FUTURE_REFERENCE"}
        x=synchronization(r,shadow,ref,comp)
        self.assertEqual(x["legacy_status"],"BLOCKED");self.assertEqual(x["legacy_age_days"],9)
        self.assertTrue(x["refresh_required"]);self.assertEqual(x["capture"]["status"],"SLEEVE_ONLY")
        self.assertAlmostEqual(x["capture"]["matched_nav_fraction"],.6)
        self.assertAlmostEqual(sum(x["capture"]["weights"]),1.)
        for row in r["panel"]["rows"]:
            if row[0]=="0" and row[1]==d:row[-1]=None
        self.assertEqual(synchronization(r,shadow,ref,comp)["capture"]["reason"],"UNVERIFIED_HELD_IDENTITY")

    def test_fixed_sensitivity_preserves_constraints(self):
        from econometrics_shadow_followups import sensitivity
        from econometrics_shadow_solver import solve_diagnostic
        w0=np.full(10,.1);cov=np.eye(10)*.01;mu=np.linspace(-.02,.02,10)
        w,_=solve_diagnostic(cov,mu,w0)
        s={"inputs":{"asset_ids":[str(i) for i in range(10)],"return_vectors":{"POOLED_OLS":mu.tolist()}},
           "risk_matrices":{"EWMA":cov.tolist()},"portfolios":[{"name":"EWMA__POOLED_OLS","weights":w.tolist()},{"name":"EWMA__MIN_VARIANCE","weights":w0.tolist()}]}
        x=sensitivity(s)
        self.assertEqual(len(x["scenarios"]),5)
        for row in x["scenarios"]:
            self.assertEqual(row["status"],"SHADOW_ONLY")
            self.assertAlmostEqual(sum(row["weights"]),1.)
            self.assertLessEqual(row["turnover_vs_equal_weight"],.10+1e-8)

if __name__=="__main__":unittest.main()

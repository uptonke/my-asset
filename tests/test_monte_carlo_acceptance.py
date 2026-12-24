import sys
import io
import copy
from contextlib import redirect_stdout
from pathlib import Path
from datetime import date,timedelta
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_research as mc
import monte_carlo_acceptance as gate
import monte_carlo_history as hist
import monte_carlo_factor as fac


class AcceptanceTests(unittest.TestCase):
    def fixture(self):
        dates=[str(date(2022,1,1)+timedelta(days=7*i)) for i in range(156)]
        r=np.random.default_rng(42).normal(.001,.02,(156,2))
        assets=[{"asset_id":"asset:"+t+":TWD","ticker":t,"kind":"asset",
                 "identity_status":"VERIFIED_PROVIDER_ID","currency":"TWD"} for t in ("A","B")]
        panel={"timestamps":dates,"observed_at":"2025-01-01T00:00:00Z",
               "assets":assets,"columns":["asset_id","timestamp","twd_total_return_proxy"],
               "rows":[[a["asset_id"],d,float(r[i,j])] for i,d in enumerate(dates) for j,a in enumerate(assets)]}
        holdings=[{"ticker":t,"currency":"TWD","bucket":"taiwan_equity","weight":w,
                   "market_value_twd":w*100} for t,w in zip(("A","B",gate.CASH),(.5,.4,.1))]
        ex={"as_of":dates[-1],"basis":"RECONSTRUCTED_LEDGER","holdings":holdings,
            "model_nav_twd":100.,"nav_gap_pct":0.,"warnings":[]}
        parent={"execution_permission":False,"nav_as_of":dates[-1],"generated_at":"2025-01-01T00:00:00Z",
                "portfolio_risk":{"exposure":ex}}
        detail={"research_only":True,"execution_permission":False,"status":"RESEARCH_ONLY","panel":panel}
        return parent,detail

    @patch("econometrics_panel.validate_panel")
    def test_panel_alignment_and_no_drop(self,validator):
        p,d=self.fixture()
        dates,r,w,*_=gate.panel_inputs(p,d)
        self.assertEqual(r.shape,(156,2))
        self.assertEqual(w,[.5,.4])
        self.assertEqual(dates[-1],p["nav_as_of"])
        d["panel"]["rows"][-1][-1]=None
        with self.assertRaisesRegex(gate.Blocked,"INSUFFICIENT_COMMON_HISTORY"):
            gate.panel_inputs(p,d)

    @patch("econometrics_panel.validate_panel")
    def test_date_identity_weight_gates(self,validator):
        p,d=self.fixture()
        p["nav_as_of"]="2025-01-01"
        with self.assertRaisesRegex(gate.Blocked,"DATE_MISMATCH"):
            gate.panel_inputs(p,d)
        p,d=self.fixture()
        d["panel"]["assets"][0]["currency"]="USD"
        with self.assertRaisesRegex(gate.Blocked,"CURRENCY"):
            gate.panel_inputs(p,d)
        p,d=self.fixture()
        p["portfolio_risk"]["exposure"]["holdings"][0]["weight"]=.7
        with self.assertRaisesRegex(gate.Blocked,"WEIGHT_SUM"):
            gate.panel_inputs(p,d)

    def test_public_failure_codes_are_allowlisted(self):
        self.assertEqual(gate.public_code("INSUFFICIENT_COMMON_HISTORY"),
                         "INSUFFICIENT_COMMON_HISTORY")
        self.assertEqual(gate.public_code("PRIVATE_TICKER=ABC weight=.25"),"UNKNOWN_FAILURE")
        self.assertEqual(gate.public_code(None),"UNKNOWN_FAILURE")
        with patch.object(gate,"load_private",side_effect=gate.Blocked("PRIVATE_TICKER=ABC")):
            with patch.object(sys,"argv",["mc"]):
                out=io.StringIO()
                with redirect_stdout(out):
                    rc=gate.main()
        self.assertEqual(rc,1)
        self.assertEqual(out.getvalue(),"MC_ACCEPTANCE_INCOMPLETE reason=UNKNOWN_FAILURE\n")

    def test_private_load_reports_only_operational_category(self):
        with patch.object(gate,"load_private",side_effect=gate.Blocked("PRIVATE_DETAIL_UNAVAILABLE")):
            with patch.object(sys,"argv",["mc"]):
                out=io.StringIO()
                with redirect_stdout(out):
                    rc=gate.main()
        self.assertEqual(rc,1)
        self.assertEqual(out.getvalue(),"MC_ACCEPTANCE_INCOMPLETE reason=PRIVATE_DETAIL_UNAVAILABLE\n")

    @patch("econometrics_panel.validate_panel")
    def test_blocked_build_has_safe_reason(self,validator):
        p,d=self.fixture()
        d["panel"]["rows"][-1][-1]=None
        out=gate.build(p,d,n_sims=1000)
        self.assertEqual(out["status"],"BLOCKED")
        self.assertEqual(out["reason"],"INSUFFICIENT_COMMON_HISTORY")

    @patch("econometrics_panel.validate_panel")
    def test_extended_history_same_identity_and_matched_overlap(self,validator):
        p,d=self.fixture()
        extended=copy.deepcopy(d["panel"])
        canonical=d["panel"]
        canonical["timestamps"]=canonical["timestamps"][-70:]
        canonical["rows"]=[r for r in canonical["rows"] if r[1] in canonical["timestamps"]]
        d["extended_history"]={"panel":extended}
        selected,audit=hist.select_history(p,d,gate.panel_inputs)
        self.assertEqual(audit["selected"],"EXTENDED")
        self.assertEqual(audit["canonical"]["common_contiguous_weeks"],70)
        self.assertEqual(len(selected[1][0]),156)
        # A genuine overlap revision blocks extended selection, not canonical.
        extended["rows"][-1][-1]+=.01
        selected,audit=hist.select_history(p,d,gate.panel_inputs)
        self.assertEqual(audit["selected"],"CANONICAL")
        self.assertEqual(audit["extended_status"],"OVERLAP_CONFLICT_OR_UNVERIFIED")
        self.assertEqual(len(selected[1][0]),70)

    @patch("econometrics_panel.validate_panel")
    def test_short_lane_does_not_pass_full_gate(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["timestamps"]=panel["timestamps"][-70:]
        panel["rows"]=[r for r in panel["rows"] if r[1] in panel["timestamps"]]
        out=gate.build(p,d,n_sims=1000,horizon=4)
        self.assertEqual(out["status"],"PARTIAL_RESEARCH")
        self.assertEqual(out["reason"],"SHORT_HISTORY_RESEARCH_ONLY")
        self.assertEqual(set(out["simulation"]["models"]),set(mc.SHORT_MODELS))
        self.assertFalse(out["sample_eligibility"]["full_gate_eligible"])
        cov=out["conditional_covariance_research"]
        self.assertEqual(cov["models"]["EWMA_SHRINK_0.25"]["status"],"RESEARCH_ONLY")
        self.assertEqual(cov["models"]["HYBRID_T_EWMA_SHRINK_0.25"]["status"],"DEGENERATES_TO_EWMA")
        self.assertEqual(cov["models"]["HYBRID_T_EWMA_SHRINK_0.25"]["fallback_count"],2)
        self.assertAlmostEqual(cov["models"]["HYBRID_T_EWMA_SHRINK_0.25"]["fallback_weight"],.9)

    @patch("econometrics_panel.validate_panel")
    def test_coverage_detects_limiting_internal_gap(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["rows"][-2*20-1][-1]=None
        selected,audit=hist.select_history(p,d,gate.panel_inputs)
        self.assertIsNone(selected)
        self.assertEqual(len(audit["canonical"]["limiting_assets"]),1)
        self.assertIn("INTERNAL_GAP",[a["classification"] for a in audit["canonical"]["assets"]])

    @patch("econometrics_panel.validate_panel")
    def test_short_static_minimum_cannot_admit_garch(self,validator):
        p,d=self.fixture()
        dates,r,w,*_=gate.panel_inputs(p,d)
        with self.assertRaisesRegex(ValueError,"MODEL_SAMPLE_ELIGIBILITY"):
            mc.simulate(dates[-70:],r[-70:],w,dates[-1],models=("GARCH_T",),
                        minimum=52,n_sims=1000)

    @patch("econometrics_panel.validate_panel")
    def test_factor_scenario_and_subset_are_separate(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        dates=panel["timestamps"]
        rng=np.random.default_rng(8)
        factor=rng.normal(.001,.025,len(dates))
        for row in panel["rows"]:
            i=dates.index(row[1])
            j=0 if row[0]=="asset:A:TWD" else 1
            row[-1]=float((.8+j*.4)*factor[i]+rng.normal(0,.005))
            if j==1 and i<len(dates)-70:row[-1]=None
        panel["assets"].append({"asset_id":"benchmark:taiwan_equity","kind":"benchmark",
                               "identity_status":"CONFIGURED_PROXY","provider_symbol":"INDEX"})
        panel["rows"] += [["benchmark:taiwan_equity",day,float(v)] for day,v in zip(dates,factor)]
        inputs=gate.panel_inputs(p,d,minimum=0)
        a=fac.factor_scenario(panel,inputs,4,1000,42)
        self.assertEqual(a["status"],"RESEARCH_ONLY")
        self.assertEqual(a,fac.factor_scenario(panel,inputs,4,1000,42))
        self.assertEqual(len(a["evidence"]),2)
        self.assertEqual(a["factor_weeks"],104)
        self.assertEqual(a["residual_weeks"],70)
        b=fac.eligible_comparison(panel,inputs,4,1000,42)
        self.assertEqual(b["status"],"RESEARCH_ONLY")
        self.assertAlmostEqual(b["excluded_weight"],.4)
        self.assertEqual(b["comparison_weeks"],70)
        self.assertTrue(b["separate_long_window_subset"]["not_directly_comparable"])
        self.assertFalse(b["execution_permission"])
        self.assertNotEqual(b["full"],b["frozen_subset"])

    @patch("econometrics_panel.validate_panel")
    def test_missing_factor_blocks_without_asset_drop(self,validator):
        p,d=self.fixture()
        inputs=gate.panel_inputs(p,d,minimum=0)
        out=fac.factor_scenario(d["panel"],inputs,4,1000,42)
        self.assertEqual(out["status"],"BLOCKED")
        self.assertNotIn("tail",out)

    @patch("econometrics_panel.validate_panel")
    def test_short_lane_model_failure_is_distinguished(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["timestamps"]=panel["timestamps"][-70:]
        panel["rows"]=[r for r in panel["rows"] if r[1] in panel["timestamps"]]
        # Identical held returns make the unshrunk covariance singular.
        records={r[1]:r[-1] for r in panel["rows"] if r[0]=="asset:A:TWD"}
        for r in panel["rows"]:
            if r[0]=="asset:B:TWD":r[-1]=records[r[1]]
        out=gate.build(p,d,n_sims=1000,horizon=4)
        self.assertEqual(out["status"],"PARTIAL_RESEARCH")
        self.assertEqual(out["reason"],"SHORT_HISTORY_MODELS_INCOMPLETE")

    @patch("econometrics_panel.validate_panel")
    def test_factor_diagnostics_identify_self_proxy_and_missing_proxy(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["assets"][0]["provider_symbol"]="INDEX"
        panel["assets"].append({"asset_id":"benchmark:taiwan_equity","kind":"benchmark",
                               "identity_status":"CONFIGURED_PROXY","provider_symbol":"INDEX"})
        p["portfolio_risk"]["exposure"]["holdings"][1]["bucket"]="gold"
        inputs=gate.panel_inputs(p,d,minimum=0)
        out=fac.factor_scenario(panel,inputs,4,1000,42)
        self.assertEqual(out["status"],"BLOCKED")
        self.assertEqual(out["diagnostics"]["blocking_reasons"],
                         ["DIRECT_FACTOR_IDENTITY_UNVERIFIED","BUCKET_PROXY_UNAVAILABLE"])
        self.assertEqual(len(out["diagnostics"]["assets"]),2)
        self.assertNotIn("tail",out)

    @patch("econometrics_panel.validate_panel")
    def test_factor_diagnostics_short_proxy(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["assets"].append({"asset_id":"benchmark:taiwan_equity","kind":"benchmark",
                               "identity_status":"CONFIGURED_PROXY","provider_symbol":"INDEX"})
        dates=panel["timestamps"]
        panel["rows"] += [["benchmark:taiwan_equity",day,.001*(i%5)] for i,day in enumerate(dates[-40:])]
        inputs=gate.panel_inputs(p,d,minimum=0)
        out=fac.factor_scenario(panel,inputs,4,1000,42)
        self.assertEqual(out["reason"],"FACTOR_HISTORY_INSUFFICIENT")
        self.assertEqual(out["diagnostics"]["common_factor_weeks"],40)
        self.assertEqual(out["diagnostics"]["assets"][0]["pair_weeks"],40)

    @patch("econometrics_panel.validate_panel")
    def test_overlap_diagnostic_pinpoints_conflicting_asset(self,validator):
        p,d=self.fixture()
        extended=copy.deepcopy(d["panel"])
        extended["rows"][-1][-1]+=.002
        d["extended_history"]={"panel":extended}
        selected,audit=hist.select_history(p,d,gate.panel_inputs)
        self.assertEqual(audit["selected"],"CANONICAL")
        self.assertEqual(audit["extended_reason"],"VALUE_CONFLICT")
        details=audit["overlap"]["asset_details"]
        self.assertEqual(sum(a["changed_pairs"] for a in details),1)
        bad=[a for a in details if a["status"]=="VALUE_CONFLICT"][0]
        self.assertEqual(bad["asset_id"],"asset:B:TWD")
        self.assertAlmostEqual(bad["max_abs_difference_bp"],20.)
        self.assertEqual(bad["max_difference_date"],d["panel"]["timestamps"][-1])

    def test_signed_chart_uses_common_scale_without_dropping_negative_values(self):
        def record(v,e):
            return {"status":"RESEARCH_ONLY","tail":{"0.95":{"var_loss":v,"es_loss":e}}}
        out=gate.risk_comparison_chart({"models":{"A":record(-.02,.04),"B":record(.10,.20)}},{})
        self.assertAlmostEqual(out["axis_abs_max"],.20)
        a,b=out["rows"]
        self.assertAlmostEqual(a["var95_left"],45.)
        self.assertAlmostEqual(a["var95_width"],5.)
        self.assertAlmostEqual(b["es95_left"],50.)
        self.assertAlmostEqual(b["es95_width"],50.)
        self.assertEqual(gate.risk_comparison_chart({}, {})["rows"],[])

    @patch("econometrics_panel.validate_panel")
    def test_verified_direct_factor_and_return_conflict(self,validator):
        p,d=self.fixture()
        panel=d["panel"]
        panel["assets"][0]["provider_symbol"]="INDEX"
        panel["assets"].append({"asset_id":"benchmark:taiwan_equity","kind":"benchmark",
                               "identity_status":"CONFIGURED_PROXY","provider_symbol":"INDEX",
                               "currency":"TWD"})
        factor_rows=[["benchmark:taiwan_equity",r[1],r[-1]] for r in panel["rows"]
                     if r[0]=="asset:A:TWD"]
        panel["rows"]+=factor_rows
        inputs=gate.panel_inputs(p,d,minimum=0)
        result=fac.factor_scenario(panel,inputs,4,1000,42)
        self.assertEqual(result["status"],"RESEARCH_ONLY")
        a=result["evidence"][0]
        self.assertEqual(a["mode"],"DIRECT_FACTOR")
        self.assertEqual(a["verified_weeks"],104)
        self.assertEqual(a["alpha_log"],0.)
        self.assertEqual(a["beta"],1.)
        self.assertIsNone(a["conditional_holdout_rmse"])
        factor_rows[-1][-1]+=.001
        result=fac.factor_scenario(panel,inputs,4,1000,42)
        self.assertEqual(result["reason"],"DIRECT_FACTOR_RETURN_CONFLICT")
        self.assertNotIn("tail",result)

    def test_reconciliation_decomposes_local_and_fx_exactly(self):
        d="2025-01-11";prev="2025-01-04"
        def records(price,fx):
            ret=price/100*fx/30-1
            return {prev:{"adjusted_price":100.,"fx_rate":30.},
                    d:{"adjusted_price":price,"fx_rate":fx,"twd_total_return_proxy":ret}}
        a,b=records(102.,31.),records(103.,32.)
        out=hist.conflict_components(a,b,d)
        self.assertEqual(out["classification"],"LOCAL_AND_FX")
        self.assertAlmostEqual(out["reconciliation_residual_bp"],0.,places=8)
        self.assertAlmostEqual(out["local_contribution_bp"]+out["fx_contribution_bp"],
                               (b[d]["twd_total_return_proxy"]-a[d]["twd_total_return_proxy"])*10000)
        b[d]["twd_total_return_proxy"]+=.01
        self.assertEqual(hist.conflict_components(a,b,d)["classification"],"RETURN_IDENTITY_MISMATCH")
        del b[prev]
        self.assertEqual(hist.conflict_components(a,b,d)["classification"],"ENDPOINTS_UNVERIFIED")

    def test_positive_only_chart_uses_entire_track(self):
        r={"status":"RESEARCH_ONLY","tail":{"0.95":{"var_loss":.1,"es_loss":.2}}}
        out=gate.risk_comparison_chart({"models":{"NORMAL_SAMPLE":r}},{})
        self.assertFalse(out["signed_axis"])
        self.assertEqual(out["rows"][0]["var95_left"],0.)
        self.assertAlmostEqual(out["rows"][0]["var95_width"],50.)
        self.assertAlmostEqual(out["rows"][0]["es95_width"],100.)
        self.assertEqual(out["rows"][0]["label"],"Normal Sample")

    def test_clipping_paired_and_no_survivor_bias(self):
        r=np.random.default_rng(12).normal(0,.03,(156,1))
        a=gate.clipping_audit(r,np.array([1.]),[[0.,0.,0.]],4,2000,42)
        self.assertEqual(a["clipped_tail"],a["unclipped_tail"])
        self.assertEqual(a["clipped_lower_steps"],0)
        b=gate.clipping_audit(r,np.array([1.]),[[52.,-2.,0.]],4,2000,42)
        self.assertGreater(b["nonpositive_gross_steps"],0)
        self.assertIsNone(b["unclipped_tail"])

    def test_real_garch_fits_and_paths(self):
        rng=np.random.default_rng(42)
        n=1600
        y=np.zeros(n);v=.0004
        for i in range(n):
            y[i]=np.sqrt(v)*rng.standard_t(7)*np.sqrt(5/7)
            v=.00002+.13*y[i]**2+.82*v
        dates=[str(date(1990,1,6)+timedelta(days=7*i)) for i in range(n)]
        out=mc.simulate(dates,np.expm1(y[:,None]),[.9],dates[-1],
                        models=("GARCH_NORMAL","GARCH_T"),n_sims=1000,horizon=4)
        for name,m in out["models"].items():
            self.assertEqual(m["status"],"RESEARCH_ONLY",(name,m))
            self.assertGreaterEqual(m["tail"]["0.95"]["es_loss"],m["tail"]["0.95"]["var_loss"])

    @patch("econometrics_panel.validate_panel")
    @patch.object(mc,"garch_fit")
    def test_all_models_pipeline(self,fit,validator):
        fit.return_value=(np.array([.0004,.0004]),np.array([.00002,.00002]),
                          np.array([.08,.08]),np.array([.87,.87]),np.array([6.,8.]))
        p,d=self.fixture()
        out=gate.build(p,d,n_sims=1000,horizon=4)
        self.assertEqual(out["status"],"RESEARCH_ONLY")
        self.assertEqual(set(out["simulation"]["models"]),set(mc.MODELS))
        self.assertFalse(out["execution_permission"])
        # Default-off: opt-in innovation_diagnostics must not be present unless requested.
        self.assertNotIn("innovation_diagnostics",out)

    @patch("econometrics_panel.validate_panel")
    @patch.object(mc,"garch_fit")
    def test_innovation_diagnostics_opt_in_and_failure_isolation(self,fit,validator):
        fit.return_value=(np.array([.0004,.0004]),np.array([.00002,.00002]),
                          np.array([.08,.08]),np.array([.87,.87]),np.array([6.,8.]))
        p,d=self.fixture()
        sentinel={"status":"RESEARCH_ONLY","research_only":True,"execution_permission":False,
                  "trade_signal_enabled":False,"promotion_authorized":False,"winner_selected":False}
        with patch("monte_carlo_innovation_eval.build_private_panel_innovation_report",return_value=sentinel) as mock_fn:
            out=gate.build(p,d,n_sims=1000,horizon=4,innovation_diagnostics=True)
        mock_fn.assert_called_once()
        self.assertEqual(out["status"],"RESEARCH_ONLY")
        self.assertEqual(out["innovation_diagnostics"],sentinel)

        # Failure in optional innovation diagnostics must never break or alter core acceptance status.
        with patch("monte_carlo_innovation_eval.build_private_panel_innovation_report",side_effect=RuntimeError("SECRET_TICKER=XYZ")):
            out_fail=gate.build(p,d,n_sims=1000,horizon=4,innovation_diagnostics=True)
        self.assertEqual(out_fail["status"],"RESEARCH_ONLY")
        self.assertEqual(out_fail["innovation_diagnostics"]["status"],"BLOCKED")
        self.assertEqual(out_fail["innovation_diagnostics"]["reason"],"INNOVATION_DIAGNOSTICS_BUILD_FAILED")
        self.assertNotIn("SECRET_TICKER",str(out_fail["innovation_diagnostics"]))

    def test_cli_innovation_diagnostics_flag_preserves_allowlisted_stdout(self):
        import json
        import os
        import stat
        import tempfile

        p,d=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            out_path=Path(tmp)/"mc_out.json"
            fake_result={"status":"RESEARCH_ONLY","innovation_diagnostics":{"status":"RESEARCH_ONLY"}}
            with patch.object(gate,"load_private",return_value=(p,d)):
                with patch.object(gate,"build",return_value=fake_result) as mock_build:
                    with patch.object(sys,"argv",["mc","--innovation-diagnostics","--n-sims","1000","--output",str(out_path)]):
                        buf=io.StringIO()
                        with redirect_stdout(buf):
                            rc=gate.main()
            self.assertEqual(rc,0)
            self.assertEqual(buf.getvalue(),"MC_ACCEPTANCE_COMPLETE\n")
            mock_build.assert_called_once_with(p,d,n_sims=1000,backtesting=False,innovation_diagnostics=True)
            self.assertEqual(stat.S_IMODE(os.stat(out_path).st_mode),0o600)
            self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")),fake_result)


if __name__=="__main__":
    unittest.main()

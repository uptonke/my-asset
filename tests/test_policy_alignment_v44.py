import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_benchmark_alignment import clean_adjusted_closures
from performance_benchmark_governance import policy_versions,matched_bf
from performance_total_return import policy_config
from performance_policy_monitoring import allocation_versions,build_policy_monitoring

NOW=datetime(2026,12,1,tzinfo=timezone.utc)
D=pd.Timestamp("2026-11-28")

class ClosureTests(unittest.TestCase):
    def fixture(self):
        official=pd.Series([100.,101.,102.,103.,104.,105.],index=pd.to_datetime(
            ["2026-10-15","2026-10-16","2026-10-19","2026-10-20","2026-10-21","2026-10-22"]))
        raw=pd.concat([official,pd.Series([105.,105.,106.],index=pd.to_datetime(["2026-10-23","2026-10-26","2026-10-27"]))])
        return raw,official
    @patch("performance_twse_recovery.required_session",return_value=pd.Timestamp("2026-10-22"))
    @patch("performance_benchmark_alignment.required_session",return_value=pd.Timestamp("2026-10-22"))
    def test_verified_closure_preserves_adjusted_values(self,a,b):
        raw,official=self.fixture()
        adj=raw*.9
        r,audit=clean_adjusted_closures("0050",adj,pd.Timestamp("2026-10-01"),raw_loader=lambda:raw,official_loader=lambda t,d:official)
        self.assertNotIn(pd.Timestamp("2026-10-23"),r.index)
        self.assertNotIn(pd.Timestamp("2026-10-26"),r.index)
        self.assertEqual(r.loc["2026-10-22"],adj.loc["2026-10-22"])
        self.assertEqual(len(audit),2)
        self.assertTrue(all(x["status"]=="VERIFIED_REMOVED_CLOSED_ROW" for x in audit))
        # A missing adjusted mark is never reconstructed from the raw source.
        r,audit=clean_adjusted_closures("0050",adj.drop(pd.Timestamp("2026-10-22")),pd.Timestamp("2026-10-01"),raw_loader=lambda:raw,official_loader=lambda t,d:official)
        self.assertNotIn(pd.Timestamp("2026-10-22"),r.index)
        self.assertFalse(audit[0]["adjusted_expected_present"])
    @patch("performance_twse_recovery.required_session",return_value=pd.Timestamp("2026-10-22"))
    @patch("performance_benchmark_alignment.required_session",return_value=pd.Timestamp("2026-10-22"))
    def test_rejected_overlap_does_not_remove(self,a,b):
        raw,official=self.fixture()
        adj=raw*.9
        r,audit=clean_adjusted_closures("0050",adj,pd.Timestamp("2026-10-01"),raw_loader=lambda:raw,official_loader=lambda t,d:official*2)
        pd.testing.assert_series_equal(r,adj)
        self.assertTrue(all(x["status"]=="REJECTED" for x in audit))
    def test_bf_mismatch_discloses_both_returns(self):
        c=policy_config({});c["version_id"]="illustrative-v1"
        a=pd.Timestamp("2026-11-21")
        r={"start":str(a.date()),"end":str(D.date()),"policy_version":"illustrative-v1",
           "portfolio_return_pct":2.,"benchmark_return_pct":1.,"active_return_pp":1.}
        bf=dict(r,benchmark_return_pct=1.2,active_return_pp=.8)
        matched_bf({a:100.,D:102.},[],{}, {},{"periods":[r]},[c],None,{"benchmark":c,"periods":[bf]})
        self.assertEqual(r["bf_status"],"RETURN_BASIS_MISMATCH")
        self.assertAlmostEqual(r["bf_diagnostics"]["difference_pp"]["benchmark_return_pct"],.2)

class PolicyTests(unittest.TestCase):
    def fixture(self):
        w={"global_equity":.5,"taiwan_equity":.2,"crypto":.1,"gold":.05,"cash":.15}
        policy={"version_id":"allocation-2026-11-21","approved":True,"approved_at":"2026-11-20T00:00:00Z","effective_date":"2026-11-21",
                "targets":w,"bands":{g:{"min":max(0,v-.05),"max":v+.05} for g,v in w.items()},
                "limits":{"max_crypto_risk_share_pct":25,"max_unmapped_pct":10}}
        ex={"as_of":str(D.date()),"basis":"VALID_AUTOMATED_CAPTURE","cutoff":"2026-11-27","model_nav_twd":1000.,"nav_gap_pct":0.,"later_ledger_events":0,
            "holdings":[{"ticker":g,"bucket":g,"currency":"TWD" if g in ("taiwan_equity","cash") else "USD","weight":v}
                        for g,v in {"global_equity":.45,"taiwan_equity":.2,"crypto":.2,"gold":.05,"cash":.1}.items()]}
        window={"status":"RESEARCH_ONLY","observations":52,"start":"2025-11-28","end":"2026-11-27","groups":[
                {"bucket":h["bucket"],"weight_pct":h["weight"]*100,"risk_share_pct":v} for h,v in zip(ex["holdings"],[40,20,35,6,-1])]}
        risk={"exposure":ex,"risk_windows":{"52":window},"combined_lookthrough":{"mapped_equity_pct":60.,"unmapped_pct":12.,"non_equity_pct":28.}}
        return policy,risk
    def test_no_policy_does_not_infer_targets(self):
        _,risk=self.fixture()
        g={"illustrative_policy":policy_config({})}
        r=build_policy_monitoring({D:1000.},risk,None,g,NOW)
        self.assertEqual(r["status"],"NO_APPROVED_ALLOCATION_POLICY")
        crypto=next(x for x in r["rows"] if x["bucket"]=="crypto")
        self.assertAlmostEqual(crypto["actual_pct"],20.)
        self.assertAlmostEqual(crypto["risk_share_pct"],35.)
        self.assertEqual(crypto["band_status"],"NO_APPROVED_TARGET")
        self.assertNotIn("target_pct",crypto)
        self.assertFalse(r["execution_permission"])
    def test_approved_band_and_risk_limits(self):
        p,risk=self.fixture()
        raw={"schema_version":1,"versions":[],"allocation_versions":[p]}
        self.assertEqual(policy_versions(raw,NOW),[])
        r=build_policy_monitoring({D:1000.},risk,raw,{},NOW)
        self.assertEqual(r["status"],"DEVIATION_REVIEW")
        self.assertTrue(r["observed_breach"])
        self.assertAlmostEqual(r["one_way_target_distance_pct"],10.)
        self.assertEqual(next(x for x in r["rows"] if x["bucket"]=="crypto")["band_status"],"ABOVE_MAX")
        self.assertTrue(all(x["status"]=="ABOVE_LIMIT" for x in r["limit_checks"]))
        risk["risk_windows"]={}
        r=build_policy_monitoring({D:1000.},risk,raw,{},NOW)
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        self.assertTrue(r["observed_breach"])
    def test_future_or_invalid_policy(self):
        p,risk=self.fixture()
        future=dict(p,version_id="allocation-2027-01-02",effective_date="2027-01-02")
        r=build_policy_monitoring({D:1000.},risk,{"allocation_versions":[future]}, {},NOW)
        self.assertEqual(r["status"],"WAITING_POLICY_EFFECTIVE_NAV")
        with self.assertRaises(ValueError):allocation_versions({"allocation_versions":[dict(p,effective_date="2026-11-20")]},NOW)
        with self.assertRaises(ValueError):allocation_versions({"allocation_versions":[dict(p,targets={"cash":1})]},NOW)
    def test_stale_exposure_or_bad_risk_weights(self):
        p,risk=self.fixture()
        risk["risk_windows"]["52"]["groups"][0]["weight_pct"]=99
        r=build_policy_monitoring({D:1000.},risk,{"allocation_versions":[p]}, {},NOW)
        self.assertEqual(r["risk_sample"]["status"],"UNAVAILABLE")
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        risk["exposure"]["as_of"]="2026-11-21"
        r=build_policy_monitoring({D:1000.},risk,{"allocation_versions":[p]}, {},NOW)
        self.assertEqual(r["exposure_status"],"UNAVAILABLE")

if __name__=="__main__":unittest.main()

import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_benchmark_governance import policy_versions,legacy_policy_for_report,benchmark_lane,benchmark_interval,matched_bf
from performance_total_return import policy_config
from performance_active_risk import weekly_blocks,risk_stats,build_active_risk

NOW=datetime(2026,12,1,tzinfo=timezone.utc)

def version(effective,approved="2026-04-01T00:00:00+00:00",weights=None):
    c=policy_config({})
    return {"version_id":"policy-"+effective,"approved":True,"approved_at":approved,"effective_date":effective,
            "weights":weights or c["weights"],"proxies":c["proxies"],"currency":c["currency"],
            "return_basis":c["return_basis"],"rebalance":c["rebalance"]}

def row(a,b,p=1.,q=.5,vid="illustrative-v1",effects=None,screen=True):
    r={"start":str(a.date()),"end":str(b.date()),"portfolio_return_pct":p,"benchmark_return_pct":q,
       "active_return_pp":p-q,"policy_version":vid}
    if effects is not None:
        r.update(bf_status="MATCHED_RESEARCH_ONLY",bf_effects_pp=effects,
                 bf_quality={"status":"RESEARCH_SCREEN_PASS" if screen else "REVIEW_REQUIRED"})
    return r

class GovernanceTests(unittest.TestCase):
    def test_no_auto_approval_and_legacy(self):
        self.assertEqual(policy_versions(None,NOW),[])
        v=version("2026-04-11")
        legacy={k:v[k] for k in ("approved","approved_at","effective_date","weights")}
        r=policy_versions(legacy,NOW)
        self.assertTrue(r[0]["legacy_record"])
        self.assertEqual(r[0]["version_id"],"legacy-2026-04-11")
        self.assertEqual(policy_versions({"schema_version":1,"versions":[legacy,version("2026-07-04")]},NOW)[0]["version_id"],r[0]["version_id"])

    def test_prospective_validation_and_no_rewrite(self):
        a=version("2026-04-11")
        b=version("2026-07-04",approved="2026-07-01T00:00:00+00:00")
        c=version("2027-01-02",approved="2026-11-30T00:00:00+00:00")
        raw={"schema_version":1,"versions":[a,b,c]}
        self.assertEqual(len(policy_versions(raw,NOW)),3)
        nav={pd.Timestamp("2026-11-28"):100.}
        self.assertEqual(legacy_policy_for_report(raw,nav,NOW)["version_id"],b["version_id"])
        for invalid in [version("2026-03-01"),dict(b,proxies={}),dict(b,approved=False),dict(b,weights={"cash":1.})]:
            with self.assertRaises(ValueError):policy_versions({"schema_version":1,"versions":[a,invalid]},NOW)
        with self.assertRaises(ValueError):policy_versions({"schema_version":1,"versions":[b,a]},NOW)

    @patch("performance_benchmark_governance.benchmark_interval")
    def test_policy_boundary_no_backfill_or_mix(self,m):
        m.side_effect=lambda c,bm,a,b:(c["weights"]["cash"]*.1,dict.fromkeys(c["weights"],.1))
        a,b,c,d,e=pd.date_range("2026-04-04",periods=5,freq="7D")
        w={"global_equity":.5,"taiwan_equity":.1,"cash":.3,"gold":.05,"crypto":.05}
        versions=policy_versions({"schema_version":1,"versions":[version("2026-04-10"),version("2026-04-20",weights=w)]},NOW)
        r=benchmark_lane(dict.fromkeys([a,b,c,d,e],100.),[],versions,None,True)
        self.assertEqual(r["excluded_by_policy_scope"],1)
        self.assertEqual([z["policy_version"] for z in r["periods"]],["policy-2026-04-10","policy-2026-04-10","policy-2026-04-20"])
        self.assertAlmostEqual(r["periods"][-1]["benchmark_return_pct"],3.)
        self.assertEqual(r["latest_segment"]["policy_versions"],["policy-2026-04-10","policy-2026-04-20"])

    def test_crypto_mark_exact_and_missing_no_fallback(self):
        a,b=pd.to_datetime(["2026-04-11","2026-04-18"])
        cfg=policy_config({})
        cfg["weights"]={g:float(g=="crypto") for g in cfg["weights"]}
        p=pd.Series([100.,110.],index=[a,b])
        fx=pd.Series([30.,33.],index=[a,b])
        r,_=benchmark_interval(cfg,({"crypto":p},fx),a,b)
        self.assertAlmostEqual(r,.21)
        with self.assertRaises(ValueError):
            benchmark_interval(cfg,({"crypto":p.iloc[:1]},fx),a,b)

    def test_bf_requires_identical_returns(self):
        a,b=pd.to_datetime(["2026-04-11","2026-04-18"])
        cfg=policy_config({})
        cfg["version_id"]="illustrative-v1"
        r=row(a,b,p=2.,q=1.)
        legacy={"benchmark":cfg,"periods":[dict(r,benchmark_return_pct=1.1)]}
        lane={"periods":[r]}
        matched_bf({a:100.,b:102.},[],{}, {},lane,[cfg],None,legacy)
        self.assertEqual(r["bf_status"],"RETURN_BASIS_MISMATCH")

class ActiveRiskTests(unittest.TestCase):
    def test_extra_snapshot_compounds_and_missing_saturday_excludes(self):
        a=pd.Timestamp("2026-11-07");b=a+pd.Timedelta(days=7)
        c=b+pd.Timedelta(days=7);d=c+pd.Timedelta(days=7)
        x=a+pd.Timedelta(days=5)
        nav=dict.fromkeys([a,x,b,d],100.)
        rows=[row(a,x,1.,.5,effects={"selection:global_equity":.5,"nav_bridge":0.}),
              row(x,b,2.,1.,effects={"selection:global_equity":.8,"nav_bridge":.2}),
              row(b,d,3.,2.)]
        result,skipped=weekly_blocks(nav,{"periods":rows})
        self.assertEqual(len(result),1)
        self.assertEqual(len(skipped),2)
        self.assertAlmostEqual(result[0]["portfolio_return_pct"],3.02)
        self.assertAlmostEqual(result[0]["benchmark_return_pct"],1.505)
        self.assertAlmostEqual(sum(result[0]["bf_effects_pp"].values()),result[0]["active_return_pp"])
        self.assertEqual(result[0]["subperiod_count"],2)

    def test_same_sample_covariance_identity_and_negative_component(self):
        dates=pd.date_range("2025-01-04",periods=31,freq="7D")
        rows=[]
        for i,(a,b) in enumerate(zip(dates[:-1],dates[1:])):
            active=.2+(-1)**i*.5
            rows.append(row(a,b,p=active,q=0.,effects={"selection:global_equity":2*active,"nav_bridge":-active},screen=i<25))
        for r in rows:r["screen_pass"]=r["bf_quality"]["status"]=="RESEARCH_SCREEN_PASS"
        r=risk_stats(rows,True)
        expected=np.std([x["active_return_pp"] for x in rows],ddof=1)*np.sqrt(52)
        self.assertAlmostEqual(r["tracking_error_annual_pct"],expected)
        self.assertAlmostEqual(sum(x["tracking_error_contribution_pp"] for x in r["contributions"]),expected)
        self.assertTrue(any(x["tracking_error_contribution_pp"]<0 for x in r["contributions"]))
        self.assertAlmostEqual(r["information_ratio"],.2*52/expected)
        self.assertEqual(risk_stats(rows[:25],True)["status"],"INSUFFICIENT_SAMPLE")
        self.assertIsNone(risk_stats(rows[:25])["tracking_error_annual_pct"])

    def test_distinct_bf_sample_never_reuses_full_te(self):
        dates=pd.date_range("2025-01-04",periods=32,freq="7D")
        rows=[]
        for i,(a,b) in enumerate(zip(dates[:-1],dates[1:])):
            p=((-1)**i*.5) if i<28 else 5.
            rows.append(row(a,b,p,0.,effects={"nav_bridge":p} if i<28 else None,screen=i<20))
        g={"illustrative":{"approved":False,"periods":rows}}
        r=build_active_risk(dict.fromkeys(dates,100.),g)["illustrative"]
        self.assertEqual(r["full"]["sample_count"],31)
        self.assertEqual(r["bf_matched"]["sample_count"],28)
        self.assertEqual(r["screen_pass"]["status"],"INSUFFICIENT_SAMPLE")
        self.assertNotAlmostEqual(r["full"]["tracking_error_annual_pct"],r["bf_matched"]["tracking_error_annual_pct"])
        self.assertAlmostEqual(r["bf_matched"]["identity_error_pp"],0.)

    def test_zero_te_and_component_identity_fail(self):
        dates=pd.date_range("2025-01-04",periods=27,freq="7D")
        rows=[row(a,b,.5,0.,effects={"nav_bridge":.5}) for a,b in zip(dates[:-1],dates[1:])]
        r=risk_stats(rows,True)
        self.assertEqual(r["status"],"ZERO_TRACKING_ERROR")
        self.assertIsNone(r["information_ratio"])
        rows[0]["bf_effects_pp"]={"nav_bridge":0.}
        self.assertEqual(risk_stats(rows,True)["status"],"COMPONENT_IDENTITY_FAIL")

if __name__=="__main__":unittest.main()

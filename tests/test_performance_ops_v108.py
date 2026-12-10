import sys
import unittest
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_ops_v108 import annotate,base_stamp,reuse_report,source_hash

class OpsTests(unittest.TestCase):
    def fixture(self):
        row={"ledger_data":[{"x":1}],"history_data":[{"x":2}],"attribution_benchmark_policy":None}
        detail={"version":"v1","status":"RESEARCH_ONLY","research_only":True,"execution_permission":False}
        old={"engine_version":"engine","generated_at":"2026-12-01T00:00:00+00:00","nav_as_of":"2026-11-28",
             "report_id":"old","production_diagnostics":{"source_fingerprint":source_hash(row)},
             "financial_econometrics":{"version":"v1"},"mc_optimizer_research":{"status":"PARTIAL_RESEARCH"},
             "monte_carlo_research":{"status":"RESEARCH_ONLY"}}
        row["performance_attribution"]=old
        return row,detail

    def test_reuse_and_rejection(self):
        row,detail=self.fixture()
        fresh=lambda row,now:None
        p=reuse_report(row,detail,"engine",fresh)
        self.assertEqual(p["financial_econometrics"],detail)
        self.assertEqual(p["monte_carlo_research"],row["performance_attribution"]["monte_carlo_research"])
        with self.assertRaisesRegex(ValueError,"STALE"):reuse_report(row,detail,"engine",lambda row,now:"stale")
        with self.assertRaisesRegex(ValueError,"ENGINE"):reuse_report(row,detail,"new",fresh)
        with self.assertRaisesRegex(ValueError,"DETAIL"):reuse_report(row,{**detail,"version":"v0"},"engine",fresh)
        row["ledger_data"][0]["x"]=2
        with self.assertRaisesRegex(ValueError,"SOURCE"):reuse_report(row,detail,"engine",fresh)
        row["performance_attribution"]=None
        with self.assertRaisesRegex(ValueError,"MISSING"):reuse_report(row,detail,"engine",fresh)

    def test_same_base_preserves_other_module_and_original_age(self):
        row,detail=self.fixture();old=row["performance_attribution"]
        p=reuse_report(row,detail,"engine",lambda row,now:None)
        p["mc_optimizer_research"]={"status":"RESEARCH_ONLY","new":True}
        annotate(p,old,"MC_OPT",reuse=True,updated=["mc_optimizer_research"],now="2026-12-03T00:00:00+00:00")
        p["generated_at"]="2026-12-03T00:00:00+00:00"
        self.assertEqual(base_stamp(p),old["generated_at"])
        m=p["ops_metadata"]["modules"]
        self.assertEqual(m["monte_carlo_research"]["state"],"RETAINED_SAME_BASE")
        self.assertEqual(m["monte_carlo_research"]["generated_at"],old["generated_at"])
        self.assertEqual(m["mc_optimizer_research"]["state"],"UPDATED")
        self.assertEqual(p["ops_retained_research"],{})
        self.assertEqual(old["mc_optimizer_research"]["status"],"PARTIAL_RESEARCH")

    def test_full_refresh_never_reattaches_stale_optional_results(self):
        row,detail=self.fixture();old=row["performance_attribution"]
        p={"nav_as_of":"2026-12-05","financial_econometrics":detail}
        annotate(p,old,"BASE",reuse=False,updated=[],now="2026-12-06T00:00:00+00:00")
        self.assertNotIn("monte_carlo_research",p)
        m=p["ops_retained_research"]["monte_carlo_research"]
        self.assertEqual(m["state"],"STALE_NOT_ACTIVE")
        self.assertEqual(m["result"],old["monte_carlo_research"])
        nxt={"nav_as_of":"2026-12-05","financial_econometrics":detail,"monte_carlo_research":{"new":True}}
        annotate(nxt,p,"ALL",reuse=False,updated=["monte_carlo_research"],now="2026-12-07T00:00:00+00:00")
        self.assertNotIn("monte_carlo_research",nxt["ops_retained_research"])
        self.assertIn("mc_optimizer_research",nxt["ops_retained_research"])

    def test_wrappers_and_lock_contract(self):
        root=Path(__file__).resolve().parents[1]/".github"/"workflows"
        for name,mode in (("update-financial-econometrics.yml","ECON"),("update-monte-carlo-research.yml","MC"),("update-mc-optimizer-research.yml","MC_OPT"),("update-all-private-research.yml","ALL"),("research-performance-diagnostics.yml","DIAGNOSTICS")):
            s=(root/name).read_text()
            self.assertIn("uses: ./.github/workflows/update-private-performance-attribution.yml",s)
            self.assertIn("mode: "+mode,s)
            self.assertIn("refs/heads/main",s)
            self.assertNotIn("group: private-performance-attribution",s)
        s=(root/"update-private-performance-attribution.yml").read_text()
        self.assertIn("group: private-performance-attribution",s)
        self.assertIn("workflow_call:",s)
        self.assertIn("workflow_dispatch:\n  workflow_call:",s)

if __name__=="__main__":
    unittest.main()

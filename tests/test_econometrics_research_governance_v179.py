import sys
import unittest
import math
from datetime import date,timedelta
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_dsr_v179 import (expected_standard_max,expected_max,psr,moments,conditional_grid,
    dependence,weekly_proxy,trial_audit,build,NAMES,COSTS,N_GRID,digest)

def fixture(n=110):
    start=date(2023,1,2)
    ds=[(start+timedelta(weeks=i)).isoformat() for i in range(n)]
    a=np.random.default_rng(8).normal(.002,.02,(n,5))
    scenarios=[];trials=[]
    for cost in COSTS:
        scenarios.append({"cost_multiplier":cost,"common_observations":n,"period_matrix":{
            "dates":list(ds),"candidate_names":list(NAMES),"net_returns":a.tolist()}})
        for method in NAMES:
            s={"engine":"COST_WALK_FORWARD","method":method,"cost_multiplier":cost,
               "source_input_sha256":"a"*64,"config_sha256":"b"*64,"train_start":"2022-01-01",
               "train_end":"2022-12-29","execution_date":"2022-12-30",
               "test_start":ds[0],"test_end":ds[-1]}
            trials.append({"trial_id":digest(s),"specification":s,"status":"OK"})
    return {"status":"RESEARCH_ONLY","basis":"FIXED_PUBLIC_ILLUSTRATIVE_UNIVERSE_CONTAMINATED",
            "source_input_sha256":"a"*64,"artifact_sha256":"c"*64,"scenarios":scenarios,"trials":trials}

class DSRTests(unittest.TestCase):
    def test_expected_max(self):
        self.assertEqual(expected_standard_max(1),0)
        self.assertAlmostEqual(expected_standard_max(2),1/math.sqrt(math.pi),places=8)
        self.assertTrue(all(expected_standard_max(a)<expected_standard_max(b) for a,b in zip(N_GRID,N_GRID[1:])))
        self.assertAlmostEqual(expected_max(10,.2)["expected_max_sharpe"],.2*expected_standard_max(10))
    def test_psr(self):
        self.assertEqual(psr(.2,.2,104,0,3),.5)
        self.assertGreater(psr(.2,0,104,0,3),.95)
        self.assertLess(psr(.2,.3,104,0,3),.5)
        with self.assertRaises(ValueError):psr(.2,0,104,2,3)
    def test_moments_and_grid(self):
        x=np.random.default_rng(5).normal(.01,.04,160)
        m=moments(x)
        self.assertAlmostEqual(m["sharpe_zero_rate_proxy"],x.mean()/x.std(ddof=1))
        g=conditional_grid(x,.1)
        self.assertEqual(len(g),len(N_GRID)*3)
        fixed=[r["conditional_dsr"] for r in g if r["dispersion_scale"]==1]
        self.assertTrue(all(a>=b for a,b in zip(fixed,fixed[1:])))
        self.assertEqual(conditional_grid(np.ones(160),.1),[])
    def test_dependence_not_n(self):
        x=np.arange(20,dtype=float)
        r=dependence(np.column_stack([x]*5))
        self.assertAlmostEqual(r["participation_ratio_effective_dimension"],1.)
        self.assertIsNone(r["independent_trial_count"])
    def test_weekly_gap(self):
        ds=["2026-01-05","2026-01-06","2026-01-12","2026-01-13","2026-01-26","2026-02-02","2026-02-09"]
        a=np.full((len(ds),5),.01)
        r=weekly_proxy(ds,a)
        self.assertEqual(r["missing_calendar_weeks"],1)
        self.assertEqual(r["longest_contiguous_n"],1)
        self.assertEqual(len(r["invalid_intervals"]),1)
        self.assertAlmostEqual(r["weekly_rows"][0]["returns"][0],1.01**2-1)
    def test_full_contract_never_admits_formal(self):
        s=fixture();r=build(s)
        self.assertEqual(r["status"],"READINESS_DIAGNOSTIC")
        self.assertEqual(r["trial_audit"]["source_trial_records"],15)
        self.assertIsNone(r["formal_dsr"])
        self.assertFalse(r["inference_permission"])
        self.assertEqual(r["scenarios"][1]["calendar_audit"]["longest_contiguous_n"],108)
        self.assertEqual(r["scenarios"][1]["conditional_status"],"HYPOTHETICAL_DIAGNOSTIC_ONLY")
        self.assertEqual(len(r["scenarios"][1]["conditional_dsr_grid"]),5)
    def test_insufficient_and_missing_trial(self):
        r=build(fixture(90))
        self.assertEqual(r["scenarios"][0]["conditional_status"],"BLOCKED_INSUFFICIENT_CONTIGUOUS_WEEKS")
        self.assertEqual(r["scenarios"][0]["conditional_dsr_grid"],[])
        s=fixture();s["trials"].pop()
        self.assertEqual(build(s)["status"],"BLOCKED")
    def test_cost_family_and_identity(self):
        s=fixture();s["trials"][0]["trial_id"]="x"
        self.assertEqual(build(s)["status"],"BLOCKED")
        s=fixture()
        s["scenarios"][1]["period_matrix"]["dates"][1]="2023-01-10"
        # Mutate one scenario only: verify the fault is actually injected.
        self.assertEqual(s["scenarios"][0]["period_matrix"]["dates"][1],"2023-01-09")
        self.assertEqual(s["scenarios"][2]["period_matrix"]["dates"][1],"2023-01-09")
        with self.assertRaisesRegex(ValueError,"COST_ALIGNMENT"):
            trial_audit(s)
        self.assertEqual(build(s)["status"],"BLOCKED")

if __name__=="__main__":unittest.main()

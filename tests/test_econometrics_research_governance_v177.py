import sys
import unittest
import math
from datetime import date,timedelta
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_research_robustness_v177 import (block_indices,conditional_mean,calculate,holm_fixed,
    FAMILY,NAMES,HORIZONS,build,pvalue,digest)

class BootstrapTests(unittest.TestCase):
    def test_blocks_joint_indices(self):
        for method in ("moving","circular","stationary"):
            a=block_indices(104,8,50,method,19)
            self.assertEqual(a.shape,(50,104))
            self.assertTrue(np.all((a>=0)&(a<104)))
            np.testing.assert_array_equal(a,block_indices(104,8,50,method,19))
            if method!="stationary":
                for i in range(0,104,8):
                    x=a[:,i:i+8]
                    np.testing.assert_array_equal(np.diff(x,axis=1)%104,np.ones_like(x[:,1:]))
        a=block_indices(104,8,200,"moving",19)
        self.assertTrue(np.all(np.diff(a[:,:8],axis=1)==1))
    def test_moving_expectation(self):
        x=np.arange(5,dtype=float)[:,None]
        vals=[np.mean(np.r_[x[i:i+3,0],x[j:j+2,0]]) for i in range(3) for j in range(3)]
        self.assertAlmostEqual(float(conditional_mean(x,3,"moving")[0]),np.mean(vals))
    def test_rc_manual_oracle(self):
        rng=np.random.default_rng(11)
        d=rng.normal(size=(104,3));d[:,0]+=.3
        idx=block_indices(104,8,299,"stationary",17)
        stat=np.max(d.mean(axis=0))
        null=np.max(d[idx].mean(axis=1)-d.mean(axis=0),axis=1)
        expected=(1+np.sum(null>=stat))/300
        a=calculate(d,8,"stationary",299,17)
        self.assertAlmostEqual(a["rc"]["p_value"],expected)
        self.assertGreaterEqual(a["spa"]["p_consistent"],a["spa"]["p_lower"])
        self.assertLessEqual(a["spa"]["p_consistent"],a["spa"]["p_upper"])
    def test_spa_fixed_scale_oracle(self):
        rng=np.random.default_rng(22)
        d=rng.normal(size=(104,3))*np.array([.1,3.,10.])+np.array([.03,-2.,.4])
        a=calculate(d,8,"stationary",499,42)
        mu=d.mean(axis=0);root=np.sqrt(len(d))
        means=d[block_indices(104,8,499,"stationary",42)].mean(axis=1)
        omega=root*means.std(axis=0,ddof=1)
        z=root*mu/omega
        cutoff=np.sqrt(2*np.log(np.log(len(d))))
        observed=max(0.,max(z))
        shift=np.where(z<-cutoff,mu,0.)
        null=np.maximum(0,np.max(root*(means-mu+shift)/omega,axis=1))
        self.assertAlmostEqual(a["spa"]["statistic"],observed)
        self.assertAlmostEqual(a["spa"]["p_consistent"],pvalue(null,observed))
        # Candidate-specific positive scaling leaves standardized SPA unchanged.
        b=calculate(d*np.array([100.,.1,2.]),8,"stationary",499,42)
        self.assertAlmostEqual(a["spa"]["p_consistent"],b["spa"]["p_consistent"])
    def test_degenerate_and_null(self):
        a=calculate(np.ones((104,2)),8,"stationary",99,42)
        self.assertIsNone(a["spa"]["p_consistent"])
        self.assertEqual(a["spa"]["status"],"DEGENERATE_CANDIDATE_VARIANCE")
        d=np.random.default_rng(3).normal(0,.1,(104,3))-2
        a=calculate(d,8,"stationary",199,42)
        self.assertEqual(a["spa"]["p_consistent"],1.)
        self.assertEqual(a["rc"]["p_value"],1.)
        self.assertEqual(pvalue(np.zeros(99),1),.01)
    def test_holm_missing_slots(self):
        vals=dict.fromkeys(FAMILY,None);vals[FAMILY[0]]=.01;vals[FAMILY[1]]=.02
        a=holm_fixed(vals)
        self.assertAlmostEqual(a[FAMILY[0]],.06)
        self.assertAlmostEqual(a[FAMILY[1]],.1)
        self.assertIsNone(a[FAMILY[2]])

def fixture():
    ds=[(date(2024,1,6)+timedelta(weeks=i)).isoformat() for i in range(104)]
    rng=np.random.default_rng(7)
    horizons=[]
    ids=[str(i) for i in range(10)]
    for h in HORIZONS:
        rows=[{"origin":d,"target":(date.fromisoformat(d)+timedelta(weeks=h)).isoformat(),
               "losses":v.tolist(),"asset_ids":ids,"asset_count":10}
              for d,v in zip(ds,rng.uniform(.01,.1,(104,5)))]
        horizons.append({"horizon":h,"origins":rows})
    trials=[]
    for i in range(0,104,4):
        for m in NAMES:
            spec={"engine":"ECON_PANEL","protocol":"PURGED_EXPANDING_104","model":m,
                  "fit_origin":ds[i],"test_start":ds[i],"test_end":ds[i+3],"train_end":"2023-12-30"}
            trials.append({"specification":spec,"trial_id":digest(spec),"status":"RESEARCH_ONLY"})
    return {"protocol":"PURGED_EXPANDING_104","basis":"RETROSPECTIVE_CURRENT_VINTAGE_CONTAMINATED",
            "candidate_names":list(NAMES),"scheduled_origins":104,"trials":trials,"horizons":horizons}

class FamilyTests(unittest.TestCase):
    def test_fixed_family_and_flags(self):
        a=build(fixture())
        self.assertEqual(a["status"],"RETROSPECTIVE_DIAGNOSTIC")
        self.assertEqual(a["available_primary_tests"],6)
        self.assertEqual(a["family_size"],6)
        self.assertFalse(a["inference_permission"])
        self.assertFalse(a["formal_confirmation"])
        self.assertTrue(all(len(h["sensitivities"])==9 for h in a["horizons"]))
        self.assertTrue(all(h["primary"]["method"]=="stationary" for h in a["horizons"]))
    def test_missing_trial_blocks(self):
        x=fixture();x["trials"].pop()
        self.assertEqual(build(x)["status"],"BLOCKED")
    def test_missing_loss_no_drop(self):
        x=fixture();x["horizons"][0]["origins"][3]["losses"]=None
        a=build(x)
        self.assertEqual(a["horizons"][0]["reason"],"INCOMPLETE_COMMON_SAMPLE")
        self.assertEqual(a["available_primary_tests"],4)
        self.assertEqual(a["family_size"],6)
    def test_calendar_and_protocol(self):
        x=fixture();x["protocol"]="PURGED_EXPANDING_EXISTING"
        self.assertEqual(build(x)["reason"],"REQUIRES_EXTENDED_RETROSPECTIVE_PANEL")
        x=fixture();x["horizons"][1]["origins"][3]["target"]="2025-01-01"
        self.assertEqual(build(x)["horizons"][1]["reason"],"TARGET_ALIGNMENT")

if __name__=="__main__":unittest.main()

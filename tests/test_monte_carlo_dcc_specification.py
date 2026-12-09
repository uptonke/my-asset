import sys
import unittest
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_dcc as dcc
import monte_carlo_dcc_specification as spec


class SpecificationTests(unittest.TestCase):
    def sample(self):
        rng=np.random.default_rng(271)
        z=rng.normal(size=(104,2));z[:,1]=.6*z[:,0]+.8*z[:,1]
        dates=[str(date(2022,1,1)+timedelta(weeks=i)) for i in range(len(z))]
        return dcc.fit(dates,np.expm1(.02*z),np.array([.5,.4]))

    def test_same_marginals_and_baseline(self):
        d=self.sample()
        variants=spec.variants(d)
        self.assertIs(variants["S20"],d)
        for v in variants.values():
            self.assertIs(v["initial"],d["initial"])
            self.assertIs(v["w"],d["w"])
        out=spec.risk_sensitivity(d,2,1000,42)
        self.assertEqual(out,spec.risk_sensitivity(d,2,1000,42))
        self.assertEqual(len(out["rows"]),36)
        self.assertEqual(len(out["comparisons"]),12)
        self.assertTrue(all(v["paired_seeds"]==3 for v in out["rows"]))
        self.assertTrue(all(v["complete_specs"]==3 for v in out["comparisons"]))

    def test_shared_origin_and_baseline_forecasts(self):
        d=self.sample()
        baseline=dcc.run_models(d,1,1000,42)
        f=spec.fold(d,"2026-01-03",.01,1,1000,42,baseline)
        self.assertEqual(len(f["forecasts"]),12)
        self.assertEqual(f["forecasts"]["S20_DCC_NORMAL"],dcc.bt.safe_forecast(baseline["DCC_NORMAL"]["tail"]))
        bad=spec.fold("DCC_QML_NOT_CONVERGED","2026-01-10",.02,1,1000,43,{})
        self.assertEqual(len(bad["failures"]),12)
        res=spec.summarize([f,bad],1,1000,2)
        self.assertEqual(res["status"],"PARTIAL_RESEARCH")
        for g in res["groups"].values():
            self.assertEqual(g["matched_origins"],1)
            self.assertEqual(g["planned_origins"],2)
            self.assertEqual(g["matched_status"],"INSUFFICIENT_SCORE_SAMPLE")
            self.assertEqual(len(g["models"]),6)

    def test_origin_budget_and_no_future_data(self):
        n=135
        ds=[str(date(2022,1,1)+timedelta(weeks=i)) for i in range(n)]
        rr=np.random.default_rng(4).normal(0,.01,(n,2))
        w=np.array([.5,.4])
        seen=[]
        def fit(days,r,weights):
            i=ds.index(days[-1])
            np.testing.assert_array_equal(r,rr[i-103:i+1])
            return {"diag":{"at_cap":False,"near_constant":False},"origin":days[-1]}
        def run(d,h,n,seed):
            return {m:{"status":"RESEARCH_ONLY","tail":{str(l):{"var_loss":.04,"es_loss":.06,
                "expected_tail_count":n*(1-l)} for l in dcc.mc.LEVELS}} for m in dcc.MODELS}
        def fold(d,origin,realized,h,n,seed,baseline):
            self.assertEqual(d["origin"],origin)
            seen.append((h,origin))
            return {"origin":origin,"realized_loss":realized,"forecasts":{},"failures":{}}
        with patch.object(dcc,"fit",side_effect=fit),patch.object(dcc,"run_models",side_effect=run),patch.object(spec,"fold",side_effect=fold):
            out=dcc.walk_forward(ds,rr,w,cap=104,n_sims=1000,specification=True)
        self.assertEqual(out[0]["planned_origins"],31)
        self.assertEqual(out[0]["specification_scores"]["planned_origins"],26)
        self.assertEqual([o for h,o in seen if h==1],ds[-27:-1])
        self.assertEqual(out[1]["specification_scores"]["planned_origins"],2)


if __name__=="__main__":
    unittest.main()

import sys
from pathlib import Path
from datetime import date,timedelta
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_model_risk as mr
import monte_carlo_research as mc
import monte_carlo_garch_benchmarks as gb


class ModelRiskTests(unittest.TestCase):
    def sample(self,n=108):
        ds=[str(date(2022,1,1)+timedelta(days=7*i)) for i in range(n)]
        r=np.random.default_rng(42).normal(.001,.025,(n,2))
        return ds,r

    def test_convergence_reproducible_and_reference(self):
        ds,r=self.sample()
        opts=dict(counts=(1000,2000),seeds=(42,43,44))
        x=mr.convergence(ds,r,[.5,.4],("NORMAL_SHRINK",),2,52,**opts)
        y=mr.convergence(ds,r,[.5,.4],("NORMAL_SHRINK",),2,52,**opts)
        self.assertEqual(x,y)
        rows=x["models"]["NORMAL_SHRINK"]
        self.assertEqual(rows[0]["valid_seeds"],3)
        self.assertEqual(rows[1]["levels"]["0.95"]["es_loss"]["delta_vs_largest_mean"],0.)
        v=rows[0]["levels"]["0.95"]["var_loss"]
        self.assertAlmostEqual(v["se_mean"],v["sd"]/np.sqrt(3))

    def test_bootstrap_joint_blocks_and_repeatability(self):
        ix=mr.block_indices(13,4,6,123)
        self.assertEqual(ix.shape,(6,13))
        self.assertTrue(np.all((ix[:,1:4]-ix[:,:3])%13==1))
        ds,r=self.sample()
        x=mr.parameter_bootstrap(ds,r,[.5,.4],("NORMAL_SHRINK",),2,52,reps=6,n_sims=1000)
        self.assertEqual(x["models"]["NORMAL_SHRINK"]["valid"],6)
        self.assertEqual(x,mr.parameter_bootstrap(ds,r,[.5,.4],("NORMAL_SHRINK",),2,52,reps=6,n_sims=1000))

    def test_bootstrap_failure_withholds_interval(self):
        ds,r=self.sample()
        with patch.object(mr,"run",return_value={"NORMAL_SHRINK":{"status":"UNAVAILABLE"}}):
            out=mr.parameter_bootstrap(ds,r,[.5,.4],("NORMAL_SHRINK",),1,52,reps=3,n_sims=1000)
        self.assertEqual(out["status"],"PARTIAL_RESEARCH")
        self.assertEqual(out["models"]["NORMAL_SHRINK"]["levels"],{})
        self.assertEqual(out["models"]["NORMAL_SHRINK"]["failed"],3)

    def test_cap_changes_cache_identity(self):
        ds,r=self.sample()
        y=np.log1p(r);y-=y.mean(axis=0)
        cache={}
        name=gb.MODELS[0]
        a,ea=mc.benchmark_fit(y,name,cache,persistence_cap=.98)
        b,eb=mc.benchmark_fit(y,name,cache,persistence_cap=.999)
        self.assertEqual(len(cache),2)
        self.assertTrue(all(v["persistence"]<=.98+1e-12 for v in ea))
        self.assertTrue(all(v["persistence"]<=.999+1e-12 for v in eb))
        self.assertEqual(ea[0]["persistence_cap"],.98)
        self.assertEqual(eb[0]["persistence_cap"],.999)

    def test_mcs_range_retains_equal_models_and_excludes_bad(self):
        rng=np.random.default_rng(42)
        a=rng.normal(0,1,(160,3))
        a[:,1]=a[:,0]
        a[:,2]+=5
        x=mr.mcs_range(a,("A","B","C"),block=4,reps=499)
        self.assertEqual(x["status"],"RESEARCH_ONLY")
        self.assertEqual(set(x["retained"]),{"A","B"})
        self.assertEqual(x["steps"][0]["eliminated"],"C")
        bad=np.column_stack([a[:,0],a[:,0]+1])
        self.assertEqual(mr.mcs_range(bad,("A","B"),block=4,reps=499)["status"],"BLOCKED")

    def test_mcs_gate_sparse_and_incomplete(self):
        ds,r=self.sample(101)
        f=[{"origin":d,"realized_loss":float(x[0]),
             "forecasts":{m:{"0.95":{"var":.02,"es":.04},"0.99":{"var":.04,"es":.06}}
                          for m in ("A","B")}} for d,x in zip(ds,r)]
        win={"folds":f,"planned_origins":101,"horizon_weeks":1}
        self.assertEqual(mr.mcs_window(win,("A","B"),.99,"FZ0",reps=199)["reason"],
                         "INSUFFICIENT_SAMPLE_OR_EXPECTED_TAIL")
        self.assertEqual(mr.mcs_window(win,("A","B"),.95,"PINBALL",reps=199)["status"],"RESEARCH_ONLY")
        f[3]["forecasts"].pop("B")
        self.assertEqual(mr.mcs_window(win,("A","B"),.95,"PINBALL",reps=199)["reason"],
                         "INCOMPLETE_COMMON_SEQUENCE")

    def test_dispersion_not_probability_interval(self):
        def rec(q,e):
            return {"status":"RESEARCH_ONLY","tail":{str(l):{"var_loss":q,"es_loss":e} for l in mc.LEVELS}}
        x=mr.dispersion({"A":{"A":rec(.1,.2),"B":rec(.2,.3),"X":{"status":"UNAVAILABLE"}}})
        self.assertAlmostEqual(x["levels"]["0.95"]["var_loss"]["range"],.1)
        self.assertEqual(len(x["models"]),2)

if __name__=="__main__":
    unittest.main()

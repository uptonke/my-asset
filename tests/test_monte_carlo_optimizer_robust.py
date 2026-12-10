import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_research as opt
import mc_optimizer_robust as robust


class RobustOptimizerTests(unittest.TestCase):
    def fixture(self,n=52):
        rng=np.random.default_rng(206)
        f=rng.normal(0,.025,n)
        r=np.column_stack([.001+(i+1)*.15*f+rng.normal(0,.006+i*.003,n) for i in range(6)])
        return r,np.array([.25,.15,.15,.10,.10,.10])

    def test_baseline_default_and_zero_turnover(self):
        r,w=self.fixture()
        self.assertEqual(opt.solve(r,w),opt.solve(r,w,shrink=.2,cap=.1,cost_per_side=.0025))
        for c in opt.solve(r,w,cap=0)["candidates"]:
            np.testing.assert_array_equal(c["weights"],w)
            self.assertEqual(c["turnover_oneway"],0)
        with self.assertRaises(ValueError):opt.solve(r,w,cap=-.1)
        with self.assertRaises(ValueError):opt.solve(r,w,expected_mean=[0])

    def test_specification_and_friction(self):
        r,w=self.fixture()
        b=opt.solve(r,w);d=robust.build_diagnostics(r,w,b)
        self.assertEqual(d["status"],"RESEARCH_ONLY")
        self.assertEqual(len(d["covariance_sensitivity"]),6)
        self.assertEqual(len(d["mean_sensitivity"]),3)
        self.assertEqual(len(d["friction_sensitivity"]),24)
        self.assertEqual(len(d["cross_spec_evaluation"]),5)
        np.testing.assert_allclose(np.diag(d["correlation"]),1.)
        np.testing.assert_allclose(d["correlation"],np.array(d["correlation"]).T)
        for v in d["covariance_sensitivity"]+d["mean_sensitivity"]+d["friction_sensitivity"]:
            x=np.asarray(v["weights"])
            self.assertAlmostEqual(x.sum(),w.sum(),places=7)
            self.assertTrue(np.all(x>=-opt.TOL))
            self.assertTrue(np.all(x<=np.maximum(.2,w)+opt.TOL))
            self.assertLessEqual(v["turnover_oneway"],v["turnover_cap"]+opt.TOL)
            self.assertAlmostEqual(v["cost_fraction"],2*v["cost_per_side"]*v["turnover_oneway"])
            self.assertAlmostEqual(v["mean_weekly"],float((r@x).mean()))
        for v in d["cross_spec_evaluation"]:
            self.assertEqual(len(v["sharpe_by_specification"]),9)
            self.assertEqual(v["worst_model_sharpe"],min(v["sharpe_by_specification"].values()))

    def test_minimax_epigraph_and_comparable_candidates(self):
        r,w=self.fixture(104);b=opt.solve(r,w)
        s=np.asarray(b["sample_covariance_weekly"])
        cs={str(a):robust.covariance(s,a) for a in robust.SHRINKAGES}
        v=robust.minimax(r,w,cs)
        self.assertEqual(v["status"],"RESEARCH_ONLY")
        x=np.asarray(v["weights"])
        self.assertAlmostEqual(x.sum(),w.sum(),places=7)
        self.assertLessEqual(np.abs(x-w).sum()/2,opt.CAP+opt.TOL)
        self.assertAlmostEqual(v["worst_variance_weekly"],max(x@c@x for c in cs.values()))
        self.assertLessEqual(abs(v["epigraph_residual_scaled"]),opt.TOL)
        for c in b["candidates"]:
            q=np.asarray(c["weights"])
            self.assertLessEqual(v["worst_variance_weekly"],max(q@z@q for z in cs.values())+1e-8)

    def test_model_mean_does_not_replace_sample_evaluation(self):
        r,w=self.fixture()
        mean=robust.means(r)["RECENT_26"]
        c=opt.solve(r,w,expected_mean=mean)["candidates"][2]
        self.assertAlmostEqual(c["mean_weekly"],float((r@np.array(c["weights"])).mean()))
        np.testing.assert_allclose(mean,r[-26:].mean(axis=0))


if __name__=="__main__":
    unittest.main()

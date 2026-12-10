import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_research as opt


class OptimizerResearchTests(unittest.TestCase):
    def fixture(self,n=104):
        rng=np.random.default_rng(205)
        f=rng.normal(0,.025,n)
        r=np.column_stack([.001+(i+1)*.15*f+rng.normal(0,.006+i*.003,n) for i in range(6)])
        return r,np.array([.25,.15,.15,.10,.10,.10])

    def test_constraints_and_objectives(self):
        r,w=self.fixture()
        out=opt.solve(r,w)
        self.assertEqual(out,opt.solve(r,w))
        self.assertAlmostEqual(out["cash_weight"],.15)
        self.assertGreater(out["covariance_min_eigenvalue"],0)
        cov=np.array(out["covariance_weekly"])
        np.testing.assert_allclose(cov,.8*np.cov(r,rowvar=False)+.2*np.diag(np.diag(np.cov(r,rowvar=False))))
        base,mv,ms,es=out["candidates"]
        for c in out["candidates"]:
            self.assertEqual(c["status"],"RESEARCH_ONLY")
            x=np.array(c["weights"])
            self.assertAlmostEqual(x.sum(),w.sum(),places=7)
            self.assertTrue(np.all(x>=-1e-7))
            self.assertTrue(np.all(x<=np.maximum(w,.2)+1e-7))
            self.assertLessEqual(c["turnover_oneway"],.1+1e-7)
            self.assertAlmostEqual(c["cost_fraction"],.005*c["turnover_oneway"])
        self.assertLessEqual(mv["vol_weekly"],base["vol_weekly"]+1e-8)
        self.assertGreaterEqual(ms["sharpe_zero_cash"],base["sharpe_zero_cash"]-1e-7)
        self.assertLessEqual(es["es95_plus_oneoff_cost"],base["es95_plus_oneoff_cost"]+1e-8)

    def test_short_sample_and_invalid_inputs(self):
        r,w=self.fixture(52)
        self.assertEqual(len(opt.solve(r,w)["candidates"]),4)
        with self.assertRaises(ValueError):opt.solve(r[:-1],w)
        bad=r.copy();bad[0,0]=np.nan
        with self.assertRaises(ValueError):opt.solve(bad,w)
        bad=r.copy();bad[:,0]=0
        with self.assertRaises(ValueError):opt.solve(bad,w)
        with self.assertRaises(ValueError):opt.solve(r,w*2)

    def test_fractional_tail_and_cost(self):
        r,w=self.fixture()
        out=opt.solve(r,w);c=out["candidates"][0]
        loss=np.sort(-r@w)[::-1]
        self.assertAlmostEqual(c["historical_es95_weekly"],(loss[:5].sum()+.2*loss[5])/5.2)
        self.assertEqual(c["cost_fraction"],0)
        self.assertEqual(c["turnover_oneway"],0)


if __name__=="__main__":
    unittest.main()

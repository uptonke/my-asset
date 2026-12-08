import sys
from pathlib import Path
from datetime import date,timedelta
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_research as mc
import monte_carlo_backtest as bt
import monte_carlo_garch_benchmarks as gb
from econometrics_volatility import VarianceEligibilityError


class BoundaryResearchTests(unittest.TestCase):
    def series(self,n=160):
        rng=np.random.default_rng(123)
        r=np.empty(n);v=.0004
        for i in range(n):
            r[i]=np.sqrt(v)*rng.normal()
            v=.00002+.08*r[i]**2+.87*v
        dates=[str(date(2022,1,1)+timedelta(days=7*i)) for i in range(n)]
        return dates,np.expm1(r[:,None])

    def test_rejected_parameters_retained_not_repaired(self):
        err=VarianceEligibilityError("NONSTATIONARY_VARIANCE",{"alpha[1]":.1,"beta[1]":.90000000001})
        with patch("econometrics_volatility.fit_candidate",side_effect=err):
            with self.assertRaises(mc.GarchFitFailure) as ctx:
                mc.garch_fit(np.ones((104,1)),"GARCH_NORMAL")
        item=ctx.exception.failures[0]
        self.assertEqual(item["reason"],"NONSTATIONARY_VARIANCE")
        self.assertGreater(item["rejected_parameters"]["persistence"],1.)
        self.assertEqual(item["rejected_parameters"]["boundary_class"],"WITHIN_1E_8_OF_ONE")
        result=bt.boundary_summary([{"marginal_failures":{"GARCH_NORMAL":[item]}}],["A"])
        self.assertEqual(result["GARCH_NORMAL"]["assets"][0]["near_boundary"],1)

    def test_filter_matches_manual_recursion(self):
        x=np.array([1.,-2.,.5,1.2])
        v,n=gb.conditional_variance(x,.1,.2,.7)
        expected=[np.mean(x*x)]
        for r in x:expected.append(.1+.2*r*r+.7*expected[-1])
        np.testing.assert_allclose(v,expected[:-1])
        self.assertAlmostEqual(n,expected[-1])

    def test_real_benchmark_estimates_and_path_simulation(self):
        ds,r=self.series()
        y=np.log1p(r[:,0]);y-=y.mean()
        for name in gb.MODELS:
            values,evidence=gb.fit_marginal(y,name)
            v,o,a,b,nu=values
            self.assertGreater(v,0.)
            self.assertGreater(o,0.)
            if name=="GARCH_IGARCH_NORMAL":
                self.assertAlmostEqual(a+b,1.)
                self.assertFalse(evidence["unconditional_variance_defined"])
            else:
                self.assertLessEqual(a+b,gb.CAP+1e-12)
            if name=="GARCH_CONSTRAINED_T":self.assertGreater(nu,2.)
        out=mc.simulate(ds,r,[.9],ds[-1],models=gb.MODELS,horizon=4,n_sims=1000)
        self.assertEqual(out["status"],"RESEARCH_ONLY")
        self.assertEqual(set(out["models"]),set(gb.MODELS))
        self.assertFalse(out["execution_permission"])

    def test_extended_models_do_not_change_original_intersection(self):
        ds,r=self.series(106)
        original=bt.walk_forward(ds,r,[.9],train=104,horizon=1,
            models=mc.SHORT_MODELS,jump_specs=[[1.,-.1,.05]],n_sims=1000,cap=2)
        new=bt.walk_forward(ds,r,[.9],train=104,horizon=1,
            models=mc.SHORT_MODELS,jump_specs=[[1.,-.1,.05]],n_sims=1000,cap=2,
            boundary_benchmarks=True,benchmark_cache={})
        self.assertEqual(original["matched_origins"],new["matched_origins"])
        self.assertEqual(original["models"],new["models"])
        self.assertEqual(new["boundary_benchmark_comparison"]["planned_origins"],2)
        self.assertEqual(new["reliable_coverage_comparison"]["matched_origins"],2)

    def test_window_sensitivity_uses_same_origins_and_no_future(self):
        ds,r=self.series(160)
        f={"origin":ds[155],"realized_loss":.01,"seed":42,"forecasts":{},"failures":{}}
        with patch.object(mc,"simulate",return_value={"models":{}}) as sim:
            res=bt.training_window_sensitivity(ds,r,[.9],[f],n_sims=1000)
        args=sim.call_args.args
        self.assertEqual(args[0],ds[:156])
        self.assertEqual(args[3],ds[155])
        self.assertEqual(res[0]["planned_matched_origins"],1)
        self.assertEqual(res[1]["status"],"INSUFFICIENT_HISTORY")


if __name__=="__main__":
    unittest.main()

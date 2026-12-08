import sys
from pathlib import Path
from datetime import date,timedelta
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_research as mc
import monte_carlo_backtest as bt
import monte_carlo_acceptance as gate


class BacktestTests(unittest.TestCase):
    def series(self,n=120):
        ds=[str(date(2022,1,1)+timedelta(days=7*i)) for i in range(n)]
        r=np.random.default_rng(4).normal(.001,.02,(n,2))
        return ds,r

    def test_nonoverlap_origins_and_sample_math(self):
        self.assertEqual(len(bt.origin_indices(69,52,1)),17)
        self.assertEqual(len(bt.origin_indices(69,52,13)),1)
        idx=bt.origin_indices(208,104,13)
        self.assertEqual(len(idx),8)
        self.assertTrue(all(b-a==13 for a,b in zip(idx,idx[1:])))

    def test_future_target_change_does_not_change_prior_forecast(self):
        ds,r=self.series(56)
        opts=dict(train=52,horizon=1,models=("NORMAL_SHRINK",),jump_specs=None,n_sims=1000)
        a=bt.walk_forward(ds,r,[.5,.4],**opts)
        x=r.copy();x[52]=[.3,.25]
        b=bt.walk_forward(ds,x,[.5,.4],**opts)
        self.assertEqual(a["folds"][0]["forecasts"],b["folds"][0]["forecasts"])
        self.assertNotEqual(a["folds"][0]["realized_loss"],b["folds"][0]["realized_loss"])
        self.assertLess(a["folds"][0]["origin"],a["folds"][0]["target_start"])

    def test_historical_simulation_contiguous_compound(self):
        r=np.array([[.1],[-.2],[.05]])
        got=bt.historical(r,np.array([1.]),2)
        terminal=np.array([1.1*.8-1,.8*1.05-1])
        self.assertEqual(got,mc.risk_metrics(terminal,np.zeros(2))["tail"])

    def test_coverage_sparse_and_boundary_safe(self):
        x=bt.coverage_tests([0]*17,.99)
        self.assertIsNone(x["kupiec_p"])
        self.assertIsNone(x["independence_p"])
        self.assertAlmostEqual(x["expected_exceptions"],.17)
        self.assertTrue(np.isfinite(x["kupiec_lr"]))
        self.assertTrue(np.isfinite(bt.coverage_tests([1]*17,.99)["kupiec_lr"]))
        y=bt.coverage_tests([0,0,1,1]*50,.95)
        self.assertIsNotNone(y["kupiec_p"])
        self.assertIsNotNone(y["independence_p"])
        self.assertIsNotNone(y["conditional_coverage_p"])

    def test_scores_sign_and_domain(self):
        pin,fz=bt.scores(.2,.1,.15,.95)
        self.assertAlmostEqual(pin,.095)
        self.assertAlmostEqual(fz,.1/(.05*.15)+.1/.15+np.log(.15)-1)
        self.assertIsNone(bt.scores(-.2,-.15,-.1,.95)[1])
        with self.assertRaises(ValueError):bt.scores(.2,.15,.1,.95)

    def test_matched_sample_and_no_bridge(self):
        def tail(q,e):
            return {str(v):{"var":q,"es":e} for v in mc.LEVELS}
        fs=[{"realized_loss":.2,"forecasts":{"A":tail(.1,.15),"B":tail(.12,.2)}},
            {"realized_loss":.0,"forecasts":{"A":tail(.1,.15)}},
            {"realized_loss":.3,"forecasts":{"A":tail(.1,.15),"B":tail(.12,.2)}}]
        x=bt.summarize(fs,("A","B"))
        self.assertEqual(x["matched_origins"],2)
        self.assertEqual(x["models"]["B"]["failed_origins"],1)
        self.assertIsNone(x["models"]["B"]["levels"]["0.95"]["coverage"])
        self.assertAlmostEqual(x["models"]["A"]["levels"]["0.95"]["matched_pinball"],.1425)
        fs[0]["forecasts"]["B"]=tail(-.15,-.1)
        x=bt.summarize(fs,("A","B"))
        self.assertIsNone(x["models"]["A"]["levels"]["0.95"]["matched_fz0"])

    def test_cohort_freezes_missing_history_not_renormalizing(self):
        ds,r=self.series(156)
        assets=[{"asset_id":"A"},{"asset_id":"B"}]
        panel={"timestamps":ds,"columns":["asset_id","timestamp","twd_total_return_proxy"],
               "rows":[[a["asset_id"],d,float(r[i,j]) if j==0 or i>=86 else None]
                       for j,a in enumerate(assets) for i,d in enumerate(ds)]}
        inputs=(ds[-70:],r[-70:],[.5,.4],[{"ticker":"A"},{"ticker":"B"}],assets,{})
        t,x,w,hs,aa,excluded,frozen=bt.cohort(panel,inputs,104)
        self.assertEqual(len(t),156)
        self.assertEqual(w,[.5])
        self.assertEqual(excluded,["B"])
        self.assertAlmostEqual(frozen,.4)
        self.assertEqual(x.shape,(156,1))

    def test_small_long_lane_all_requested_models_and_static_intersection(self):
        ds,r=self.series(106)
        with patch.object(mc,"garch_fit",side_effect=ValueError("TEST_FAILURE")):
            x=bt.walk_forward(ds,r,[.5,.4],train=104,horizon=1,
                 models=mc.MODELS,jump_specs=[[1.,-.1,.05]]*2,n_sims=1000,cap=2)
        self.assertEqual(x["planned_origins"],2)
        self.assertEqual(x["matched_origins"],0)
        self.assertEqual(x["static_comparison"]["matched_origins"],2)
        self.assertEqual(x["status"],"PARTIAL_RESEARCH")

    def test_no_sample_is_not_success(self):
        ds,r=self.series(52)
        x=bt.walk_forward(ds,r,[.5,.4],train=52,horizon=13,
             models=("NORMAL_SHRINK",),jump_specs=None,n_sims=1000)
        self.assertEqual(x["status"],"INSUFFICIENT_SAMPLE")
        self.assertEqual(x["planned_origins"],0)


if __name__=="__main__":
    unittest.main()

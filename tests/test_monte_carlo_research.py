import sys
from pathlib import Path
from datetime import date, timedelta
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_research as mc


class MonteCarloResearchTests(unittest.TestCase):
    def setUp(self):
        self.dates=[str(date(2022,1,1)+timedelta(days=7*i)) for i in range(156)]
        rng=np.random.default_rng(11)
        x=rng.normal(0,.025,(156,2))
        x[:,1]=.6*x[:,0]+.7*x[:,1]
        self.r=np.expm1(x)
        self.w=[.55,.35]

    def sim(self,**kwargs):
        opts=dict(models=("NORMAL_SHRINK","STUDENT_T_SHRINK","FHS_EWMA_BLOCK"),
                  n_sims=2000,horizon=4,seed=19)
        opts.update(kwargs)
        return mc.simulate(self.dates,self.r,self.w,self.dates[-1],**opts)

    def test_reproducible_and_governance(self):
        a=self.sim()
        self.assertEqual(a,self.sim())
        self.assertEqual(a["status"],"RESEARCH_ONLY")
        self.assertFalse(a["execution_permission"])
        self.assertFalse(a["trade_signal_enabled"])
        self.assertAlmostEqual(a["cash_weight"],.10)
        for model in a["models"].values():
            for tail in model["tail"].values():
                self.assertGreaterEqual(tail["es_loss"]+1e-12,tail["var_loss"])
            for dd in model["max_drawdown_quantiles"].values():
                self.assertGreaterEqual(dd,0.)
                self.assertLessEqual(dd,1.)
        self.assertNotEqual(a,self.sim(seed=20))

    def test_invalid_data_not_dropped(self):
        dates=self.dates.copy()
        dates[40]=dates[39]
        with self.assertRaisesRegex(ValueError,"GAP"):
            mc.simulate(dates,self.r,self.w,self.dates[-1])
        self.r[0,0]=np.nan
        with self.assertRaisesRegex(ValueError,"DOMAIN"):
            self.sim()

    def test_singular_covariance_visible(self):
        self.r[:,1]=self.r[:,0]
        out=self.sim(models=("NORMAL_SAMPLE","NORMAL_SHRINK"))
        self.assertEqual(out["status"],"PARTIAL_RESEARCH")
        self.assertEqual(out["models"]["NORMAL_SAMPLE"]["status"],"UNAVAILABLE")
        self.assertEqual(out["models"]["NORMAL_SHRINK"]["status"],"RESEARCH_ONLY")

    def test_jump_policy_required(self):
        a=self.sim(models=("JUMP_STRESS",))
        self.assertEqual(a["models"]["JUMP_STRESS"]["status"],"UNAVAILABLE")
        j=[[1.2,-.10,.05],[2.,-.18,.08]]
        b=self.sim(models=("JUMP_STRESS",),jump_specs=j)
        self.assertEqual(b["models"]["JUMP_STRESS"]["jump_policy_annual_log_units"],j)

    def test_garch_paths(self):
        with patch.object(mc,"garch_fit",return_value=(
            np.array([.0004,.0004]),np.array([.00002,.00002]),
            np.array([.08,.08]),np.array([.87,.87]),np.array([6.,8.]))):
            a=self.sim(models=("GARCH_NORMAL","GARCH_T"))
        self.assertEqual(a["status"],"RESEARCH_ONLY")
        self.assertNotEqual(a["models"]["GARCH_NORMAL"],a["models"]["GARCH_T"])

    def test_fractional_es_and_sign(self):
        r=np.arange(1000)/1000-.5
        m=mc.risk_metrics(r,np.zeros(1000))
        self.assertAlmostEqual(m["tail"]["0.95"]["es_loss"],.4755)
        self.assertAlmostEqual(m["tail"]["0.95"]["expected_tail_count"],50.)

    def test_hash_changes_on_same_count_edit(self):
        a=self.sim()["input_sha256"]
        self.r[0,0]+=.001
        self.assertNotEqual(a,self.sim()["input_sha256"])


if __name__=="__main__":
    unittest.main()

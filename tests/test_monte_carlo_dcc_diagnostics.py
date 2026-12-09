import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_dcc_diagnostics as diag
import monte_carlo_dcc as dcc


class DiagnosticsTests(unittest.TestCase):
    def sample(self):
        target=np.array([[1.,.2],[.2,1.]])
        nxt=np.array([[1.,.6],[.6,1.]])
        return dict(w=np.array([.4,.5]),cash=.1,initial=np.array([.01,.04]),
                    mu=np.zeros(2),omega=np.array([.001,.004]),
                    alpha=np.array([.05,.05]),beta=np.array([.85,.85]),
                    target=target,next=nxt,q=np.array([target,nxt]),
                    diag=dict(a=.04,b=.9),history_dates=["2026-01-03","2026-01-10"],
                    residuals=np.random.default_rng(8).normal(size=(78,2)))

    def test_variance_bridge(self):
        d=self.sample()
        a=diag.attribution(d,["A","B"])
        self.assertAlmostEqual(a["delta_variance"],.0032)
        self.assertAlmostEqual(a["sum_pair_contributions"],.0032)
        self.assertAlmostEqual(a["residual"],0.)
        d["next"]=d["target"]
        self.assertAlmostEqual(diag.attribution(d,["A","B"])["delta_variance"],0.)

    def test_matrix_symmetry_and_difference(self):
        m=diag.matrices(self.sample(),["A","B"])
        self.assertEqual(len(m["history"]),2)
        np.testing.assert_allclose(np.diag(m["next"]),1.)
        np.testing.assert_allclose(m["difference"],[[0,.4],[.4,0]])

    def test_sensitivity_constraints(self):
        rows=diag.sensitivity(self.sample())["specifications"]
        self.assertEqual(len(rows),5)
        for row in rows:
            self.assertEqual(row["status"],"RESEARCH_ONLY")
            self.assertLessEqual(row["persistence"],row["cap"]+1e-12)

    def test_stress_is_pd_and_matched(self):
        d=self.sample()
        x=diag.stress(d,2,1000,42)
        self.assertEqual(x,diag.stress(d,2,1000,42))
        self.assertEqual(len(x["rows"]),8)
        self.assertEqual(x["paths_per_scenario"],1000)
        for row in x["rows"]:
            self.assertEqual(row["status"],"RESEARCH_ONLY")
            self.assertGreater(row["min_eigenvalue"],0.)
            if row["scenario"]!="NEXT_FIXED":
                self.assertIn("delta",row)

    def test_seed_pairing_and_dispersion(self):
        d=self.sample()
        x=diag.simulation_noise(d,2,1000,42)
        self.assertEqual(x,diag.simulation_noise(d,2,1000,42))
        self.assertEqual(len(set(x["seeds"])),5)
        self.assertEqual(len(x["summary"]),12)
        self.assertTrue(all(v["paired_seeds"]==5 and v["sd_delta"]>=0 for v in x["summary"]))
        d["diag"]["a"]=0.
        d["next"]=d["target"].copy()
        x=diag.simulation_noise(d,2,1000,42)
        self.assertTrue(all(abs(v["mean_delta"])<1e-12 for v in x["summary"]))


if __name__=="__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_dcc as dcc


class DccTests(unittest.TestCase):
    def sample(self,n=108):
        rng=np.random.default_rng(271)
        z=rng.normal(size=(n,2))
        z[:,1]=.6*z[:,0]+.8*z[:,1]
        dates=[str(date(2022,1,1)+timedelta(weeks=i)) for i in range(n)]
        return dates,np.expm1(.02*z),np.array([.5,.4])

    def test_q_recursion_and_unit_diagonal(self):
        z=np.array([[1.,2.],[-.2,.6],[.3,-.4]])
        s=np.array([[1.,.3],[.3,1.]])
        a,b=.12,.75
        q,nxt=dcc.q_history(z,s,a,b)
        expected=[s]
        for row in z:
            expected.append((1-a-b)*s+a*np.outer(row,row)+b*expected[-1])
        np.testing.assert_allclose(q,expected[:-1])
        np.testing.assert_allclose(nxt,expected[-1])
        c=dcc.correlation(q)
        np.testing.assert_allclose(np.diagonal(c,axis1=-2,axis2=-1),1.)
        self.assertTrue(np.all(np.linalg.eigvalsh(c)>0))

    def test_real_fit_and_simulation_reproducible(self):
        ds,r,w=self.sample()
        d=dcc.fit(ds,r,w)
        self.assertEqual(d["diag"]["residual_weeks"],82)
        self.assertLessEqual(d["diag"]["persistence"],dcc.CAP+1e-12)
        self.assertGreaterEqual(d["diag"]["a"],0.)
        for name in dcc.MODELS:
            x=dcc.simulate(d,name,3,1000,42,[(0,1)])
            self.assertEqual(x,dcc.simulate(d,name,3,1000,42,[(0,1)]))
            self.assertEqual(x["status"],"RESEARCH_ONLY")
            self.assertEqual(len(x["mean_pair_correlations"]),3)
            self.assertTrue(all(q["es_loss"]>=q["var_loss"] for q in x["tail"].values()))

    def test_zero_shock_dcc_matches_ccc(self):
        ds,r,w=self.sample()
        d=dcc.fit(ds,r,w)
        d["diag"].update(a=0.,b=.9)
        d["next"]=d["target"].copy()
        for static,dynamic in (dcc.MODELS[:2],dcc.MODELS[2:]):
            x=dcc.simulate(d,static,3,1000,42,[(0,1)])
            y=dcc.simulate(d,dynamic,3,1000,42,[(0,1)])
            for level in dcc.mc.LEVELS:
                for k in ("var_loss","es_loss"):
                    self.assertAlmostEqual(x["tail"][str(level)][k],y["tail"][str(level)][k],places=12)
            np.testing.assert_allclose(x["mean_pair_correlations"],y["mean_pair_correlations"])

    def test_walk_forward_future_censoring_and_failures(self):
        ds,r,w=self.sample(108)
        seen=[]
        def fit(days,rr,ww):
            seen.append((days[-1],rr.copy()))
            return {"diag":{"at_cap":False,"near_constant":False}}
        def sim(d,h,n,seed):
            return {m:{"status":"RESEARCH_ONLY","tail":{str(l):{
                "var_loss":.04,"es_loss":.06,"expected_tail_count":n*(1-l)}
                for l in dcc.mc.LEVELS}} for m in dcc.MODELS}
        with patch.object(dcc,"fit",side_effect=fit),patch.object(dcc,"run_models",side_effect=sim):
            out=dcc.walk_forward(ds,r,w,cap=2,n_sims=1000)
        self.assertEqual(out[0]["comparison"]["matched_origins"],2)
        self.assertEqual(out[1]["status"],"INSUFFICIENT_HISTORY")
        self.assertEqual([a for a,_ in seen],ds[-3:-1])
        for day,rr in seen:
            i=ds.index(day)
            np.testing.assert_array_equal(rr,r[i-103:i+1])
        with patch.object(dcc,"fit",side_effect=ValueError("DCC_QML_NOT_CONVERGED")):
            failed=dcc.walk_forward(ds,r,w,cap=2,n_sims=1000)[0]
        self.assertEqual(failed["fit_failure_reasons"],{"DCC_QML_NOT_CONVERGED":2})
        self.assertEqual(failed["comparison"]["matched_origins"],0)

    def test_rejects_invalid_residuals_and_parameters(self):
        with self.assertRaises(ValueError):dcc.fit_correlation(np.ones((10,2)))
        with self.assertRaises(ValueError):dcc.q_history(np.ones((3,2)),np.eye(2),.4,.7)
        with self.assertRaises(ValueError):dcc.correlation(np.array([[0.,0.],[0.,1.]]))

if __name__=="__main__":
    unittest.main()

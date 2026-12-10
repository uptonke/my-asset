import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_risk_match as m
import mc_optimizer_walkforward as wf
import mc_optimizer_governance as g

class RiskMatchTests(unittest.TestCase):
    def test_exact_range_and_fee(self):
        pre=np.array([.2,.2,.6]);c=np.diag([.01,.02])
        f=m.feasibility(pre,pre[:-1],c)
        self.assertEqual(f["status"],"FEASIBLE")
        self.assertAlmostEqual(f["min_risky_share"],.2/(1-.0005))
        self.assertAlmostEqual(f["max_risky_share"],.4)
        target=np.array([.15,.15,.7])
        x=m.match(pre,target,pre[:-1],c)
        self.assertEqual(x["status"],"MATCHED")
        self.assertAlmostEqual(x["relative_risk_gap"],0)
        self.assertLessEqual(x["turnover"],.1+1e-10)
        self.assertAlmostEqual(x["fee"],.005*x["turnover"])
        x=m.match(pre,np.array([.01,.01,.98]),pre[:-1],c)
        self.assertEqual(x["reason"],"BELOW_FEASIBLE_RISK")
        self.assertEqual(x["status"],"UNMATCHED")

    def test_infeasible_mix_and_zero_turnover(self):
        pre=np.array([.4,.4,.2]);c=np.eye(2)
        f=m.feasibility(pre,np.array([1.,0.]),c)
        self.assertEqual(f["status"],"INFEASIBLE_MIX")
        f=m.feasibility(pre,pre[:-1],c,cap=0.)
        self.assertAlmostEqual(f["min_risky_share"],.8)
        self.assertAlmostEqual(f["max_risky_share"],.8)

    def test_endpoint_matches_direct_execution(self):
        pre=np.array([.18,.1,.14,.58]);c=np.diag([.01,.02,.03])
        for mix in ([.2,.3,.5],pre[:-1]):
            f=m.feasibility(pre,mix,c)
            self.assertEqual(f["status"],"FEASIBLE")
            for a in np.linspace(f["min_risky_share"],f["max_risky_share"],11):
                t=wf.full_weights(a*np.asarray(f["mix"]))
                x,fee,turn,_,res=wf.execute(pre,t)
                np.testing.assert_allclose(x,t,atol=1e-8)
                self.assertLessEqual(turn,.1+1e-10)
                self.assertAlmostEqual(res,0)
                self.assertTrue(np.all(x[:-1]<=np.maximum(.2,pre[:-1])+1e-8))

    def test_horizons_and_common_intersection(self):
        dates=[str(date(2026,1,3)+timedelta(weeks=i)) for i in range(31)]
        r=np.random.default_rng(9).normal(.001,.02,(31,2))
        pre=np.array([.15,.15,.7]);target=np.array([.1,.1,.8])
        target,fee,_,_,_=wf.execute(pre,target)
        rows=[{"date":dates[i],"training_end":dates[i-1],"rebalance":True,"pre_weights":pre.tolist(),
               "target_weights":target.tolist(),"fee_fraction":fee,
               "net_return":m.net(target,fee,r[i:i+1])} for i in (26,30)]
        walk={"lanes":[{"training_weeks":26,"test_end":dates[-1],"strategies":{n:{"weeks":rows} for n in g.MODELS}}]}
        d=m.historical(dates,r,pre[:-1],walk)
        q=next(x for x in d["lanes"][0]["groups"] if x["family"]=="PRETRADE_MIX" and x["horizon"]==4)
        self.assertEqual(q["common_matched"],1)
        for v in q["models"].values():
            self.assertEqual((v["planned"],v["eligible"],v["matched"],v["incomplete"]),(2,1,1,1))
            self.assertAlmostEqual(v["mean_excess"],0.)
            self.assertAlmostEqual(v["common_mean_excess"],0.)
            self.assertAlmostEqual(v["events"][0]["candidate_net"],m.net(target,fee,r[26:30]))
            self.assertEqual(v["events"][1]["status"],"INCOMPLETE_HORIZON")
        q=next(x for x in d["lanes"][0]["groups"] if x["family"]=="PRETRADE_MIX" and x["horizon"]==1)
        self.assertEqual(q["common_matched"],2)

    def test_projection_against_tight_lp_and_zero_weights(self):
        from scipy.optimize import linprog
        rng=np.random.default_rng(209)
        for _ in range(80):
            pre=rng.dirichlet(np.ones(16));mix=pre[:-1].copy() if _%2 else rng.dirichlet(np.ones(15))
            if _%4==0:mix[::3]=0
            mix/=mix.sum();p=pre[:-1];n=len(p);upper=np.maximum(.2,p);rate=.0025;cap=.1
            a=np.vstack((np.c_[mix,-np.eye(n)],np.c_[-mix,-np.eye(n)],np.r_[0.,np.ones(n)],
                         np.r_[1.,np.full(n,rate)],np.c_[mix,rate*upper[:,None]*np.ones((n,n))]))
            b=np.r_[p,-p,2*cap,1.,upper];obj=np.r_[1.,np.zeros(n)]
            args=dict(A_ub=a,b_ub=b,bounds=[(0,1)]+[(0,2*cap)]*n,method="highs",
                      options={"primal_feasibility_tolerance":1e-9,"dual_feasibility_tolerance":1e-9})
            lo=linprog(obj,**args);hi=linprog(-obj,**args)
            f=m.feasibility(pre,mix,np.eye(n))
            if lo.status==hi.status==2:
                self.assertEqual(f["status"],"INFEASIBLE_MIX")
            else:
                self.assertTrue(lo.success and hi.success)
                self.assertEqual(f["status"],"FEASIBLE")
                self.assertAlmostEqual(f["min_notional"],lo.x[0],places=8)
                self.assertAlmostEqual(f["max_notional"],hi.x[0],places=8)
                for z in (f["min_notional"],f["max_notional"]):
                    t,fee,turn=m._trade(pre,mix,z,cap,rate)
                    self.assertLessEqual(turn,cap+1e-12)
                    self.assertAlmostEqual(fee,2*rate*turn,places=12)
                    self.assertTrue(np.all(t[:-1]<=upper+1e-12))

    def test_failure_isolation_and_common_dates(self):
        from unittest.mock import patch
        dates=[str(date(2026,1,3)+timedelta(weeks=i)) for i in range(34)]
        r=np.random.default_rng(9).normal(.001,.02,(34,2))
        pre=np.array([.15,.15,.7]);target,fee,_,_,_=wf.execute(pre,np.array([.1,.1,.8]))
        rows=[{"date":dates[i],"training_end":dates[i-1],"rebalance":True,"pre_weights":pre.tolist(),
               "target_weights":target.tolist(),"fee_fraction":fee,"net_return":m.net(target,fee,r[i:i+1])} for i in (26,30)]
        bad=[dict(x) for x in rows];bad[0]["net_return"]+=.1
        walk={"lanes":[{"training_weeks":26,"test_end":dates[-1],"strategies":{
            n:{"weeks":bad if n==g.MODELS[0] else rows} for n in g.MODELS}}]}
        d=m.historical(dates,r,pre[:-1],walk)
        self.assertEqual(d["status"],"PARTIAL_RESEARCH")
        self.assertEqual(d["failed_events"],2) # one per family in the one-week lane
        q=next(x for x in d["lanes"][0]["groups"] if x["family"]=="PRETRADE_MIX" and x["horizon"]==1)
        self.assertEqual(q["common_dates"],[dates[30]])
        v=q["models"][g.MODELS[0]]
        self.assertEqual((v["eligible"],v["matched"],v["unmatched"],v["failed"]),(2,1,0,1))
        self.assertEqual(v["failure_reasons"],{"ONE_WEEK_REPLAY_MISMATCH":1})
        self.assertIsNone(v["unmatched_candidate_mean"])
        with patch.object(m,"match",side_effect=ValueError("FEASIBILITY_ENDPOINT_FAILED")):
            self.assertEqual(m.historical(dates,r,pre[:-1],walk)["status"],"BLOCKED")

if __name__=="__main__":unittest.main()

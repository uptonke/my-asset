import sys
import unittest
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_research as opt
import mc_optimizer_walkforward as wf


class WalkForwardTests(unittest.TestCase):
    def fixture(self,n=52):
        rng=np.random.default_rng(207)
        r=rng.normal(.001,.025,(n,4))
        ds=[str(date(2024,1,6)+timedelta(weeks=i)) for i in range(n)]
        return ds,r,np.array([.20,.18,.15,.12])

    def test_fee_and_self_financing(self):
        pre=np.array([.5,.3,.2]);target=np.array([.4,.4,.2])
        t,fee,turn,_,res=wf.execute(pre,target)
        trades=(1-fee)*t[:-1]-pre[:-1]
        self.assertAlmostEqual(fee,.0025*np.abs(trades).sum(),places=12)
        self.assertAlmostEqual(turn,np.abs(trades).sum()/2,places=12)
        self.assertLessEqual(turn,.1+1e-10)
        self.assertAlmostEqual(res,0.,places=12)
        t,fee,turn,adjusted,_=wf.execute(pre,np.array([0.,.8,.2]))
        self.assertTrue(adjusted)
        self.assertAlmostEqual(turn,.1,places=10)
        self.assertAlmostEqual(t.sum(),1.)
        t,fee,turn,_,_=wf.execute(pre,pre)
        self.assertEqual(fee,0.);self.assertEqual(turn,0.)
        with self.assertRaises(ValueError):wf.execute(pre,np.array([.4,.4,.4]))

    def test_exact_buy_hold_and_drift(self):
        ds,r,w=self.fixture(31)
        lane=wf.replay(ds,r,w,26)
        self.assertEqual(lane["completed_weeks"],5)
        self.assertIsNone(lane["failure"])
        m=lane["strategies"]["BUY_HOLD"]["metrics"]
        expected=1-w.sum()+w@np.prod(1+r[26:],axis=0)
        self.assertAlmostEqual(m["net_cumulative"],expected-1,places=12)
        self.assertEqual(m["total_turnover"],0.)
        for v in lane["strategies"].values():
            rows=v["weeks"]
            self.assertEqual([x["date"] for x in rows],ds[26:])
            self.assertAlmostEqual(v["metrics"]["net_cumulative"],np.prod([1+x["net_return"] for x in rows])-1)
            for x in rows:
                self.assertLess(x["training_end"],x["date"])
                self.assertAlmostEqual(1+x["net_return"],(1-x["fee_fraction"])*(1+x["gross_return"]))
                self.assertLessEqual(x["turnover"],opt.CAP+1e-10)
                self.assertAlmostEqual(x["fee_fraction"],2*opt.COST*x["turnover"],places=12)
                if x["rebalance"]:
                    self.assertAlmostEqual(sum(x["end_weights"]),1.)
                    self.assertTrue(np.all(np.array(x["target_weights"][:-1])<=np.maximum(.2,x["pre_weights"][:-1])+1e-7))

    def test_future_change_cannot_change_prior_targets(self):
        ds,r,w=self.fixture(31)
        a=wf.replay(ds,r,w,26)
        altered=r.copy();altered[-1]=[.3,-.2,.4,-.1]
        b=wf.replay(ds,altered,w,26)
        for name in wf.NAMES:
            x=a["strategies"][name]["weeks"];y=b["strategies"][name]["weeks"]
            self.assertEqual(x[:-1],y[:-1])
            if x[-1]["rebalance"]:np.testing.assert_array_equal(x[-1]["target_weights"],y[-1]["target_weights"])
        self.assertEqual(a["completed_weeks"],5)
        self.assertEqual(b["completed_weeks"],5)

    def test_no_skipping_failed_week(self):
        ds,r,w=self.fixture(31)
        original=wf.targets
        def fail(train,pre,name,initial):
            if name=="MIN_VARIANCE":raise ValueError("synthetic failure")
            return original(train,pre,name,initial)
        with patch.object(wf,"targets",side_effect=fail):
            lane=wf.replay(ds,r,w,26)
        self.assertEqual(lane["completed_weeks"],0)
        self.assertEqual(lane["status"],"PARTIAL_RESEARCH")
        self.assertEqual(lane["failure"]["date"],ds[26])
        self.assertTrue(all(v["metrics"] is None for v in lane["strategies"].values()))

    def test_lanes_and_zero_weight_reentry(self):
        ds,r,w=self.fixture()
        result=wf.build_walkforward(ds,r,w,["A","B","C","D"])
        self.assertEqual(result["status"],"DESCRIPTIVE_ONLY")
        self.assertEqual([x["completed_weeks"] for x in result["lanes"]],[26,0,0])
        self.assertEqual(result["lanes"][0]["test_start"],ds[26])
        self.assertEqual(result["lanes"][0]["strategies"]["BUY_HOLD"]["metrics"]["tail_mass"],1.3)
        w[0]=0
        with self.assertRaises(ValueError):opt.solve(r[:26],w)
        self.assertEqual(len(opt.solve(r[:26],w,walk_forward=True)["candidates"]),4)
        bad=ds.copy();bad[-1]=bad[-2]
        with self.assertRaises(ValueError):wf.build_walkforward(bad,r,w,["A","B","C","D"])


    def test_matched_window_and_paired_bootstrap_v209(self):
        from mc_optimizer_comparison_v209 import paired_interval, prefix, build_comparison
        ds,r,w=self.fixture(69)
        a=np.linspace(-.02,.03,43)
        self.assertEqual(paired_interval(a[:17],a[:17],4)["status"],"INSUFFICIENT_SAMPLE")
        x=paired_interval(a,a,4)
        self.assertEqual((x["lower"],x["upper"],x["observed_difference"]),(0.,0.,0.))
        self.assertEqual(x,paired_interval(a,a,4))
        with self.assertRaises(ValueError):prefix([{"completed_weeks":1,"rows":[{"date":"a"}]},{"completed_weeks":1,"rows":[{"date":"b"}]}])
        # Simple deterministic targets keep this test fast; baseline strategy still drifts.
        def fixed(train,pre,name,initial,**kw):
            if name=="BUY_HOLD":return pre.copy()
            if name=="PERIODIC_REBALANCE":return initial.copy()
            v=pre.copy();d=min(.01,v[0]);v[0]-=d;v[1]+=d
            return v
        with patch.object(wf,"targets",side_effect=fixed):
            lanes=[wf.replay(ds,r,w,k) for k in wf.TRAIN_WINDOWS]
            c=build_comparison(ds,r,w,lanes)
            self.assertEqual(c["common_window"]["dates"],ds[52:])
            self.assertEqual(c["common_window"]["status"],"INSUFFICIENT_SCORE_SAMPLE")
            a,b=c["common_window"]["lanes"]
            self.assertAlmostEqual(a["metrics"]["BUY_HOLD"]["net_cumulative"],b["metrics"]["BUY_HOLD"]["net_cumulative"],places=12)
            stress=c["cost_sensitivity"]
            self.assertEqual(stress["training_weeks"],26)
            self.assertEqual(stress["dates"],ds[26:])
            self.assertEqual([x["cost_bps"] for x in stress["scenarios"]],[25,50,100])
            fees=[x["metrics"]["MIN_VARIANCE"]["cost_initial_nav"] for x in stress["scenarios"]]
            self.assertTrue(fees[0]<fees[1]<fees[2])


if __name__=="__main__":
    unittest.main()

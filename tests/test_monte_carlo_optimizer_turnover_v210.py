import sys,unittest
from pathlib import Path
from datetime import date,timedelta
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_turnover_v210 as t
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt

class TurnoverTests(unittest.TestCase):
    def fixture(self,n=60):
        rng=np.random.default_rng(210)
        r=rng.normal(size=(n,4))*np.array([.05,.025,.012,.009])
        return [str(date(2024,1,6)+timedelta(weeks=i)) for i in range(n)],r,np.array([.20,.18,.15,.12])
    def test_penalty_reduces_single_origin_turnover_and_preserves_constraints(self):
        _,r,w=self.fixture()
        for name in t.NAMES:
            turns=[]
            for p in t.PENALTIES:
                target=t.solve_penalized(r[:26],w,name,p)
                self.assertAlmostEqual(target.sum(),1.,places=10)
                self.assertAlmostEqual(target[-1],1-w.sum(),places=8)
                self.assertTrue(np.all(target[:-1]<=np.maximum(.2,w)+opt.TOL))
                turns.append(np.abs(target[:-1]-w).sum()/2)
            self.assertTrue(all(a>=b-1e-6 for a,b in zip(turns,turns[1:])))
            self.assertLessEqual(turns[0],opt.CAP+opt.TOL)
    def test_replay_no_future_leakage_and_fee(self):
        ds,r,w=self.fixture(31)
        a,f=t.replay(ds,r,w,26,26,t.NAMES[0],.05)
        self.assertIsNone(f)
        q=r.copy();q[-1]=[.1,-.1,.2,-.2]
        b,g=t.replay(ds,q,w,26,26,t.NAMES[0],.05)
        self.assertIsNone(g)
        self.assertEqual(a[:-1],b[:-1])
        self.assertEqual(a[-1]["target_weights"],b[-1]["target_weights"])
        for x in a:
            self.assertLess(x["training_end"],x["date"])
            self.assertLessEqual(x["turnover"],opt.CAP+1e-10)
    def test_history_diagnostic_never_imputes(self):
        a={"selected":"CANONICAL","extended_status":"OVERLAP_CONFLICT_OR_UNVERIFIED","canonical":{"grid_weeks":104,"common_contiguous_weeks":69,"limiting_assets":["A"],"assets":[{"asset_id":"A","classification":"INTERNAL_GAP"}]},"overlap":{"changed_pairs":1}}
        d=t.history_diagnostic(a)
        self.assertEqual(d["lanes"][0]["weeks_to_104_plus_26_test"],61)
        self.assertEqual(d["overlap"]["changed_pairs"],1)
        self.assertEqual(d["selected"],"CANONICAL")

if __name__=="__main__":unittest.main()

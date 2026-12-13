import sys
import math
import unittest
from datetime import date,timedelta
from itertools import combinations
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_pbo_v1710 import cscv,relative_rank,scores,build,PARTITIONS
from test_econometrics_research_governance_v179 import fixture
from econometrics_dsr_v179 import NAMES

def dates(n):
    return [(date(2023,1,2)+timedelta(weeks=i)).isoformat() for i in range(n)]

def stable(n=104):
    # Equal volatility, strict ordering by mean across every split.
    v=np.tile(np.array([-.01,.01]),n//2)
    return v[:,None]+np.arange(5)[None,:]*.001

class PBOTests(unittest.TestCase):
    def test_rank_and_ties(self):
        rank,w,l,t=relative_rank([1,2,3,4,5],4)
        self.assertEqual(rank,5);self.assertAlmostEqual(w,5/6)
        self.assertAlmostEqual(l,math.log(5));self.assertEqual(t,1)
        rank,w,l,t=relative_rank([1,2,2,2,5],2)
        self.assertEqual((rank,w,l,t),(3.,.5,0.,3))
    def test_symmetric_partitions(self):
        a=stable();r=cscv(a,dates(104),NAMES,8)
        self.assertEqual(r["status"],"RETROSPECTIVE_DIAGNOSTIC")
        self.assertEqual(r["planned_splits"],70)
        self.assertEqual(r["conditional_pbo"],0.)
        seen={tuple(s["is_blocks"]) for s in r["splits"]}
        self.assertEqual(seen,set(combinations(range(8),4)))
        for s in r["splits"]:
            self.assertIn(tuple(s["oos_blocks"]),seen)
            self.assertFalse(set(s["is_blocks"])&set(s["oos_blocks"]))
            self.assertEqual(s["is_winner"],NAMES[-1])
            self.assertEqual(s["oos_rank"],5.)
    def test_manual_oracle(self):
        rng=np.random.default_rng(51)
        a=rng.normal(.001,.02,(104,5))
        r=cscv(a,dates(104),NAMES,8)
        self.assertEqual(r["valid_splits"],70)
        negative=0
        for s in r["splits"]:
            left=np.vstack([a[i*13:(i+1)*13] for i in s["is_blocks"]])
            right=np.vstack([a[i*13:(i+1)*13] for i in s["oos_blocks"]])
            si=left.mean(0)/left.std(0,ddof=1);so=right.mean(0)/right.std(0,ddof=1)
            k=int(np.argmax(si));rank=1+int(np.sum(so<so[k]))
            self.assertEqual(s["is_winner"],NAMES[k])
            self.assertAlmostEqual(s["logit"],math.log(rank/(6-rank)))
            negative+=rank<=3
        self.assertAlmostEqual(r["conditional_pbo"],negative/70)
    def test_partition_remainder_and_gaps(self):
        r=cscv(stable(),dates(104),NAMES,12)
        self.assertEqual(r["used_weeks"],96)
        self.assertEqual(r["trimmed_oldest_weeks"],dates(104)[:8])
        self.assertEqual(r["planned_splits"],924)
        ds=dates(105);ds.pop(30)
        with self.assertRaisesRegex(ValueError,"NONCONTIGUOUS"):
            cscv(stable(),ds,NAMES,8)
    def test_no_favorable_subset(self):
        a=stable();a[:,1]=a[:,0]
        self.assertEqual(cscv(a,dates(104),NAMES,8)["reason"],"DUPLICATE_RETURN_PATH")
        a=stable();a[:,0]=.001
        r=cscv(a,dates(104),NAMES,8)
        self.assertEqual(r["status"],"BLOCKED")
        self.assertIsNone(r["conditional_pbo"])
        self.assertEqual(len(r["failed_splits"]),70)
    def test_build_and_guard(self):
        r=build(fixture())
        self.assertEqual(r["status"],"READINESS_DIAGNOSTIC")
        self.assertIsNone(r["formal_pbo"])
        self.assertFalse(r["inference_permission"])
        self.assertEqual(r["scenarios"][1]["primary_result"],8)
        self.assertEqual([p["blocks"] for p in r["scenarios"][1]["partition_results"]],list(PARTITIONS))
        self.assertIsNotNone(r["scenarios"][1]["conditional_pbo"])
        r=build(fixture(90))
        self.assertEqual(r["scenarios"][1]["conditional_status"],"BLOCKED_INSUFFICIENT_CONTIGUOUS_WEEKS")
        self.assertIsNone(r["scenarios"][1]["conditional_pbo"])
        s=fixture();s["trials"].pop()
        self.assertEqual(build(s)["status"],"BLOCKED")

if __name__=="__main__":unittest.main()

import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_placebo_v178 import (prepare,transform,run,holm,fit,CANDIDATES,METHODS,
    HORIZONS,MIN_RUN,array_hash,digest)

def fixture():
    n=200;ids=[str(i) for i in range(12)]
    dates=[(date(2022,1,1)+timedelta(weeks=i)).isoformat() for i in range(n)]
    rng=np.random.default_rng(12)
    a=rng.normal(size=(n,len(ids),3))
    y=rng.normal(0,.02,(n,len(ids),3))+.01*a
    x=[{aid:tuple(a[t,j]) for j,aid in enumerate(ids)} for t in range(n)]
    labels=[{aid:tuple(y[t,j]) for j,aid in enumerate(ids)} for t in range(n)]
    return dates,x,labels,ids

def training(x,y,i):
    end=i-13
    return [(t,aid,*v,*y[t][aid]) for t in range(end+1) for aid,v in sorted(x[t].items()) if aid in y[t]],sorted(x[0]),end

class PlaceboTests(unittest.TestCase):
    def test_transforms_and_masks(self):
        ds,x,y,ids=fixture()
        # Short disconnected feature run must not survive selection.
        for t in range(5,50):x[t].pop(ids[0])
        real,rr,keep,raw=prepare(ds,x,ids)
        self.assertNotIn(ids[0],keep[0])
        self.assertIn(ids[0],keep[50])
        for method in METHODS:
            a=transform(real,rr,ds,ids,method,1)
            np.testing.assert_array_equal(np.isfinite(a),np.isfinite(real))
            self.assertEqual(array_hash(a),array_hash(transform(real,rr,ds,ids,method,1)))
            self.assertNotEqual(array_hash(a),array_hash(real))
            if method!="SYNTHETIC_NOISE":
                for j,rs in enumerate(rr):
                    for r in rs:np.testing.assert_array_equal(np.sort(a[r,j],axis=0),np.sort(real[r,j],axis=0))
    def test_joint_permutation(self):
        ds,x,_,ids=fixture()
        real,rr,_,_=prepare(ds,x,ids)
        for method in METHODS[:2]:
            # Same availability run -> shared calendar permutation.
            for t in range(len(ds)):real[t,1]=real[t,0]+100
            a=transform(real,rr,ds,ids,method,1)
            np.testing.assert_allclose(a[:,1]-a[:,0],100)
    def test_full_protocol(self):
        ds,x,y,_=fixture()
        r=run(ds,x,y,training,10,source_identity="a"*64)
        self.assertEqual(r["status"],"RETROSPECTIVE_DIAGNOSTIC")
        self.assertEqual(r["available_candidate_tests"],111)
        self.assertEqual(len(r["trials"]),26*37)
        self.assertEqual(len({t["trial_id"] for t in r["trials"]}),26*37)
        self.assertFalse(r["inference_permission"])
        for h in r["horizons"]:
            self.assertEqual(h["common_origins"],104)
            self.assertEqual(len(h["candidate_results"]),37)
            self.assertEqual(len(h["origins"][0]["losses"]),38)
            self.assertTrue(all(c["holm_p"]>=c["nominal_p"] for c in h["candidate_results"]))
            self.assertTrue(all(c["within_horizon_maxT_p"]>=c["nominal_p"] for c in h["candidate_results"]))
            self.assertTrue(all(g["variants"]==12 for g in h["placebo_groups"]))
    def test_no_label_access_in_transforms(self):
        ds,x,y,ids=fixture()
        real,rr,_,_=prepare(ds,x,ids)
        a=transform(real,rr,ds,ids,"SYNTHETIC_NOISE",1)
        y[-13]={}
        b=transform(real,rr,ds,ids,"SYNTHETIC_NOISE",1)
        self.assertEqual(array_hash(a),array_hash(b))
    def test_missing_outcomes_block_family(self):
        ds,x,y,_=fixture();y[-13]={}
        r=run(ds,x,y,training,10,source_identity="b"*64)
        self.assertEqual(r["status"],"BLOCKED")
        self.assertEqual(r["available_candidate_tests"],0)
        self.assertEqual(len(r["trials"]),962)
    def test_lookahead_rejected(self):
        ds,x,y,_=fixture()
        def bad(x,y,i):
            rec,ids,end=training(x,y,i)
            return rec,ids,end+1
        r=run(ds,x,y,bad,10,source_identity="a"*64)
        self.assertEqual(r["status"],"BLOCKED")
    def test_degenerate_and_holm(self):
        self.assertIsNone(fit(np.ones((100,3)),np.ones((100,3))))
        self.assertEqual(holm([.01,None,.04]),[.03,None,.08])

if __name__=="__main__":unittest.main()

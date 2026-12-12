import copy
import sys
import unittest
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_decision_v220 as d
import mc_optimizer_prospective as p
import mc_optimizer_walkforward as wf

class DecisionTests(unittest.TestCase):
    def fixture(self):
        rng=np.random.default_rng(220)
        training={"dates":[str(d.START-timedelta(weeks=51-i)) for i in range(52)],
                  "assets":["a","b","c","d"],"weights":[.2,.18,.15,.12],
                  "returns":(rng.normal(size=(52,4))*np.array([.05,.025,.012,.009])).tolist()}
        def hold(r,w,name,penalty):return wf.full_weights(w)
        with patch.object(d,"solve_penalized",side_effect=hold): frozen=d.capture(training)
        self.assertEqual(frozen["status"],"RESEARCH_ONLY")
        c=frozen["candidates"]["CURRENT"]
        origin={"origin":str(d.START),"status":"RESEARCH_ONLY","training":training,
            "identities":{a:{"currency":"USD","source":"s"} for a in training["assets"]},
            "candidates":{n:c for n in p.NAMES},"decision_v220":frozen}
        records=[origin]+[{"origin":str(d.START+timedelta(weeks=i)),
            "returns":{a:{"return":.5 if i==1 else .01,"currency":"USD","source":"s"} for a in training["assets"]}} for i in range(1,6)]
        now=pd.Timestamp(str(p.target_end(d.START))+"T23:59:59",tz="Asia/Taipei")+pd.Timedelta(hours=9)
        return training,frozen,records,now

    def test_frozen_candidates_and_first_vintage_settlement(self):
        training,frozen,records,now=self.fixture()
        self.assertEqual(set(frozen["candidates"]),set(d.KEYS))
        d.validate(frozen,training,str(d.START))
        z=p.settle(records,now)["decision_v220"]
        self.assertEqual(z["matured_origins"],1)
        self.assertEqual(z["registered_origins"],1)
        self.assertEqual(z["status"],"INSUFFICIENT_MATURED_ORIGINS")
        self.assertEqual(z["promotion"],"BLOCKED")
        self.assertEqual(z["archive_sha256"],d.digest(records))
        self.assertTrue(all(abs(x["mean_net"]-sum(training["weights"])*(1.01**4-1))<1e-12 for x in z["summary"]))
        self.assertTrue(all(abs(x["mean_excess_current"])<1e-12 for x in z["summary"]))
        self.assertTrue(all(x["realized_four_week_sd"] is None for x in z["summary"]))
        self.assertEqual(z["uncertainty"]["rows"],[])
        # Change the skipped lead week's return: frozen outcome must not change.
        other=copy.deepcopy(records)
        other[1]["returns"]["a"]["return"]=-.9
        self.assertEqual(p.settle(other,now)["decision_v220"]["summary"],z["summary"])

    def test_missing_observation_no_backfill_and_tamper(self):
        training,frozen,records,now=self.fixture()
        for altered in (records[:3]+records[4:],copy.deepcopy(records)):
            if len(altered)==len(records):altered[3]["returns"]["a"]["source"]="changed"
            z=p.settle(altered,now)["decision_v220"]
            self.assertEqual(z["matured_origins"],0)
            self.assertTrue(all(x["mean_net"] is None for x in z["summary"]))
        old=copy.deepcopy(records)
        old[0].pop("decision_v220")
        z=p.settle(old,now)["decision_v220"]
        self.assertEqual(z["registered_origins"],0)
        self.assertEqual(z["outcomes"][0]["status"],"NO_FROZEN_V220_ORIGIN")
        forged=copy.deepcopy(frozen);forged["candidates"][d.KEYS[1]]["fee"]=.01
        with self.assertRaises(ValueError):d.validate(forged,training,str(d.START))
        changed=copy.deepcopy(training);changed["returns"][0][0]+=.01
        with self.assertRaises(ValueError):d.validate(frozen,changed,str(d.START))

    def test_fee_and_uncertainty(self):
        training,frozen,records,now=self.fixture()
        _,pre,cov=d.inputs(training,str(d.START))
        target=pre.copy();target[0]-=.05;target[2]+=.05
        t,fee,turn,_,_=wf.execute(pre,target)
        x=d.evaluate({"target_weights":t.tolist(),"fee":fee,"turnover":turn},np.array([1.1,1.,.95,1.]),cov)
        self.assertAlmostEqual(x["gross"]-x["net"],x["fee_drag"])
        mature=[{"origin":str(d.START+timedelta(weeks=4*i)),
                 "candidates":{k:{"net":.01} for k in d.KEYS}} for i in range(26)]
        self.assertEqual(d.uncertainty(mature[:25])["rows"],[])
        u=d.uncertainty(mature)
        self.assertEqual(u["status"],"EXPLORATORY_ONLY")
        self.assertTrue(all(x["lower"]==x["upper"]==0 for b in u["rows"] for x in b["comparisons"]))
        mature[-1]["origin"]=str(d.START+timedelta(weeks=108))
        self.assertEqual(d.uncertainty(mature)["rows"],[])

if __name__=="__main__":unittest.main()

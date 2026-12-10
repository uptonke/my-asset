import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_governance as g
import mc_optimizer_prospective as p
import mc_optimizer_walkforward as wf


class GovernanceTests(unittest.TestCase):
    def test_match_exact_and_infeasible(self):
        pre=np.array([.2,.2,.6]);c=np.diag([.01,.02])
        m=g.match(pre,pre,pre,c)
        self.assertEqual(m["status"],"MATCHED")
        self.assertAlmostEqual(m["fee"],0)
        self.assertAlmostEqual(m["relative_risk_gap"],0)
        m=g.match(pre,np.array([0.,0.,1.]),pre,c)
        self.assertEqual(m["status"],"UNMATCHED")
        self.assertEqual(m["reason"],"ZERO_RISK")

    def test_binding_and_governance(self):
        dates=["2026-12-05"];r=np.array([[.01,.02]]);w=np.array([.2,.3])
        ids=["a","b"];panel={"observed_at":"2026-12-06T08:00:00+08:00"}
        import hashlib,json
        expected=hashlib.sha256(json.dumps({"dates":dates,"assets":ids,"returns":r.tolist(),"weights":w.tolist()},sort_keys=True,allow_nan=False).encode()).hexdigest()
        o={"training_weeks":1,"assets":ids,"input_sha256":expected,"as_of":dates[-1],"observed_at":panel["observed_at"],"exposure_basis":"VALID_AUTOMATED_CAPTURE","history_source":"CANONICAL"}
        self.assertEqual(g.source_binding({"nav_as_of":dates[-1]},panel,o,dates,r,w,ids)["status"],"MATCHED")
        with self.assertRaises(ValueError):g.source_binding({"nav_as_of":dates[-1]},panel,o,dates,r+.01,w,ids)
        self.assertEqual(g.governance(o,{"matched_origins":100})["status"],"BLOCKED")
        self.assertFalse(g.governance(o)["execution_permission"])

    def test_historical_event_not_continuous(self):
        dates=[str(date(2026,1,3)+timedelta(weeks=i)) for i in range(27)]
        r=np.random.default_rng(4).normal(0,.02,(27,2));w=np.array([.2,.2])
        pre=wf.full_weights(w).tolist()
        row={"date":dates[-1],"training_end":dates[-2],"rebalance":True,"pre_weights":pre,"target_weights":pre,"net_return":float(r[-1]@w)}
        walk={"lanes":[{"training_weeks":26,"strategies":{g.MODELS[0]:{"weeks":[row]}}}]}
        x=g.historical(dates,r,w,walk)["lanes"][0]["groups"][g.MODELS[0]]
        self.assertEqual(x["matched"],1)
        self.assertAlmostEqual(x["mean_excess"],0)

    def test_first_vintage_settlement_and_lead(self):
        origin=p.START
        c={"target_weights":[.2,.2,.6],"fee":0.,"turnover":0.}
        origin_row={"origin":str(origin),"status":"RESEARCH_ONLY","training":{"assets":["a","b"]},"identities":{"a":{"currency":"USD","source":"s"},"b":{"currency":"USD","source":"s"}},"candidates":{n:dict(c) for n in p.NAMES}}
        records=[origin_row]
        for i in range(1,6):
            records.append({"origin":str(origin+timedelta(weeks=i)),"status":"OBSERVATION_ONLY","returns":{a:{"return":.5 if i==1 else .01,"currency":"USD","source":"s"} for a in ("a","b")}})
        now=pd.Timestamp(str(p.target_end(origin))+"T23:59:59",tz="Asia/Taipei")+pd.Timedelta(hours=9)
        s=p.settle(records,now)
        self.assertEqual(s["matched_origins"],1)
        self.assertAlmostEqual(s["summary"]["CURRENT"]["mean_net"],.4*(1.01**4-1))
        s=p.settle([v for v in records if v["origin"]!=str(origin+timedelta(weeks=3))],now)
        self.assertEqual(s["matched_origins"],0)
        self.assertEqual(s["outcomes"][0]["status"],"MISSING_FIRST_VINTAGE_RETURN")

    def test_cro_telemetry_cannot_promote(self):
        from agent_research_telemetry_v1861 import health_payload
        ctx={"nav_date":"2026-12-05","verified_contiguous_weeks":1,"coverage":{},"policy_mc_candidates":{"MC_ALLOC_SHADOW":{"status":"RESEARCH_ONLY","reason":"OPTIMIZER_INPUT_MATCH_NOT_NUMERICAL_REPLAY","input_sha256":"a"*64,"weights":[.2]}}}
        x=health_payload(ctx,"SKIPPED_OUTSIDE_WINDOW")["policy_mc_candidates"]["MC_ALLOC_SHADOW"]
        self.assertEqual(x["status"],"RESEARCH_ONLY")
        self.assertNotIn("weights",x)
        ctx["policy_mc_candidates"]["MC_ALLOC_SHADOW"]["status"]="CANDIDATE_PASS"
        self.assertNotIn("MC_ALLOC_SHADOW",health_payload(ctx,"SKIPPED_OUTSIDE_WINDOW")["policy_mc_candidates"])


    def test_candidate_only_audit_no_fake_nav_count(self):
        from unittest.mock import patch
        from agent_research_telemetry_v1861 import health_payload,sanitize_policy_mc_candidates
        from mc_optimizer_cro_source_audit import verify_cro,same,VERSION
        v={"status":"RESEARCH_ONLY","reason":"OPTIMIZER_INPUT_MATCH_NOT_NUMERICAL_REPLAY",
           "input_sha256":"a"*64,"result_sha256":"b"*64,"sample_weeks":104,"weights":[.2]}
        candidates={"MC_ALLOC_SHADOW":v}
        self.assertNotIn("weights",sanitize_policy_mc_candidates(candidates)["MC_ALLOC_SHADOW"])
        with self.assertRaises(ValueError):
            health_payload({"nav_date":"2026-12-05","verified_contiguous_weeks":0,"policy_mc_candidates":candidates},"SKIPPED_OUTSIDE_WINDOW")
        o={"version":VERSION,"input_sha256":"a"*64,"training_weeks":104}
        with patch("mc_optimizer_cro_source_audit.shadow_evidence",return_value=v):
            self.assertEqual(verify_cro({"nav_as_of":"2026-12-05","mc_optimizer_research":o},{})["sample_weeks"],104)
        self.assertTrue(same({"a":[.1]},{"a":[.1+1e-13]}))
        self.assertFalse(same({"a":1},{"a":True}))

if __name__=="__main__":unittest.main()

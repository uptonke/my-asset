import copy
import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_research_governance_v1745 import (encode_sections,decode_sections,split_sections,
    prospective_losses,effective_n,optimizer_matrix,plus,digest)
from econometrics_research_governance_v174 import build
from test_econometrics_research_governance_v174 import fixture,RID,COMMIT

class GovernanceExtensionTests(unittest.TestCase):
    def test_blocks_roundtrip_dedup_tamper(self):
        v=build(fixture(),RID,COMMIT)
        s=split_sections(v,{"prospective":{"status":"PENDING"}})
        refs,blocks=encode_sections(s)
        self.assertEqual(decode_sections(refs,blocks),s)
        changed=copy.deepcopy(s);changed["metadata"]["report_id"]="different"
        r2,b2=encode_sections(changed)
        self.assertEqual(set(b2)-set(blocks),{r2["metadata"]})
        b2[r2["metadata"]]+="x"
        with self.assertRaisesRegex(ValueError,"BLOCK_DIGEST"):decode_sections(r2,b2)
    def test_prospective_maturity(self):
        names=["ZERO","TRAIN_MEAN"];hs=[1,4]
        f={"first_origin":"2026-12-05","models":[{"name":n} for n in names],"horizons":hs,"eligible":["a"]}
        ws=[{"origin":plus(f["first_origin"],i),"rows":[{"asset_id":"a","weekly_return":.02,
             "predictions":[[0.,0.],[.01,.04]]}]} for i in range(2)]
        e={"freeze":f,"freeze_sha256":digest(f),"weeks":ws}
        r=prospective_losses(e,names,hs,min_assets=1)
        self.assertEqual(r["horizons"][0]["origins"][0]["status"],"OBSERVED_PROXY")
        self.assertAlmostEqual(r["horizons"][0]["origins"][0]["losses"][1],.0001)
        self.assertEqual(r["horizons"][1]["origins"][0]["status"],"PENDING")
        ws[1]["origin"]=plus(f["first_origin"],4)
        r=prospective_losses(e,names,hs,min_assets=1)
        self.assertEqual(r["horizons"][1]["origins"][0]["status"],"MISSING_OUTCOME_WEEK")
        self.assertEqual(r["horizons"][0]["origins"][1]["status"],"MISSING_SIGNAL")
    def test_effective_n(self):
        d=[plus("2026-01-03",i) for i in range(104)]
        x=[math.sin(i/8) for i in range(104)]
        r=effective_n(d,x)
        self.assertEqual(r["status"],"DESCRIPTIVE_ONLY")
        self.assertLess(r["effective_n"],104)
        self.assertIsNone(effective_n(d,[0]*104)["effective_n"])
        self.assertIsNone(effective_n(d[:50]+d[51:],x[:50]+x[51:])["effective_n"])
    def test_optimizer_missing(self):
        self.assertEqual(optimizer_matrix({"status":"OK_RESEARCH_ONLY","scenarios":[{}]})["status"],"REGENERATE_OPTIMIZER_REQUIRED")
    def test_optimizer_exact(self):
        r={"status":"OK_RESEARCH_ONLY","config":{},"optimizer_assumptions":{},"period_input_sha256":"a"*64,
           "scenarios":[{"cost_multiplier":1,"period_matrix":{"candidate_names":["buy_hold"],"dates":["2026-01-05"],
             "net_returns":[[.01]],"gross_returns":[[.01]]},
             "folds":[{"train_start":"2025-01-01","train_end":"2026-01-01","execution_date":"2026-01-02",
               "test_start":"2026-01-05","test_end":"2026-01-05","methods":{"buy_hold":{"oneoff_cost_pct":0,
               "net_return_pct":1,"gross_return_pct":1,"status":"OK"}}}],
             "aggregate":{"buy_hold":{"observations":1,"net_return_pct":1}}}]}
        self.assertEqual(optimizer_matrix(r)["status"],"RESEARCH_ONLY")
        r["scenarios"][0]["period_matrix"]["net_returns"][0][0]=.02
        with self.assertRaisesRegex(ValueError,"OPTIMIZER_COST_IDENTITY"):optimizer_matrix(r)

if __name__=="__main__":unittest.main()

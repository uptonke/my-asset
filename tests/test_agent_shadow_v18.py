import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from agent_shadow_v18 import weights,dietz_week,valid_selection
class ShadowTests(unittest.TestCase):
    def test_weights(self):
        a={"status":"RECORDED_AUTOMATED_RECONCILED","nav":100,"cash":1,"holdings":[{"id":"QQQ","currency":"USD","value":66.667},{"id":"0050","currency":"TWD","value":32.333}]}
        rows=weights(a)
        self.assertEqual(sum(r["baseline_bps"] for r in rows),10000)
        self.assertTrue(all(r["baseline_bps"]==r["alternative_bps"] for r in rows))
        with self.assertRaises(ValueError):weights({**a,"cash":-1})
    def test_dietz(self):
        self.assertAlmostEqual(dietz_week(100,115,[(0,10)]),5/110)
        self.assertEqual(dietz_week(100,110,[]),0.1)
    def test_selection(self):
        rows=[["SH_WEEK_RET","RETURN","ret",1,"%"],["SH_MAX_WEIGHT","REBALANCE","weight",20,"%"]]
        x={"contract":"CRO_EVIDENCE_SELECTION_V120","focus_ids":["SH_WEEK_RET","SH_MAX_WEIGHT"],"decision_draft":"REVIEW_ONLY","scenario_draft":"NONE"}
        self.assertTrue(valid_selection(x,rows))
        self.assertFalse(valid_selection({**x,"decision_draft":"EXECUTION_REPORTED"},rows))
        self.assertFalse(valid_selection({**x,"focus_ids":["SH_WEEK_RET","SH_WEEK_RET"]},rows))
if __name__=="__main__":unittest.main()

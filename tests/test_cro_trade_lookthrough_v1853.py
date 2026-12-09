import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_trade_lookthrough_v1853 import compare_snapshots, constituent_weights

class TestLookthrough(unittest.TestCase):
    def test_fixed_snapshot_before_after(self):
        p={"holdings":[{"ticker":"AAPL","asset_class":"equity","currency":"USD","weight":.7},{"ticker":"TSM","asset_class":"equity","currency":None,"weight":.2},{"ticker":"CASH","asset_class":"cash","weight":.1}]}
        out=compare_snapshots({"QQQ":10,"VOO":5},{"QQQ":20,"VOO":5},{"QQQ":(p,{"fund":"QQQ"})},{"VOO":"MISSING"})
        self.assertEqual(out["status"],"PARTIAL_SUPPORTED_ETF_PROXY")
        self.assertAlmostEqual(out["pre"]["mapped_equity_pct_of_nav"],9)
        self.assertAlmostEqual(out["post"]["mapped_equity_pct_of_nav"],18)
        self.assertAlmostEqual(out["currency_delta_pp"]["USD"],7)
        self.assertAlmostEqual(out["currency_delta_pp"]["UNKNOWN"],2)
        self.assertIsNone(out["net_economic_fx_exposure"])
    def test_reject_bad_weights(self):
        with self.assertRaises(ValueError): constituent_weights({"holdings":[{"asset_class":"equity","ticker":"A","weight":1.2}]})
    def test_missing_is_not_zero(self):
        out=compare_snapshots({"QQQ":5},{"QQQ":10},{},{})
        self.assertEqual(out["status"],"UNAVAILABLE")
        self.assertIn("QQQ",out["missing_or_invalid_funds"])
if __name__=="__main__":unittest.main()

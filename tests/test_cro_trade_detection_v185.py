import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_trade_detection_v185 import observe, weight_proxy

NOW=datetime(2026,12,9,12,tzinfo=timezone.utc)
OLD={"date":"2026-12-01","type":"buy","ticker":"QQQ","shares":1,"price":100,"totalCashFlow":-3200}
NEW={**OLD,"date":"2026-12-09"}
def baseline(rows):
    return {**observe(rows,None,NOW),"observed_at":"2026-12-08T12:00:00+00:00"}

class TestDetection(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(baseline([OLD])["candidates"],[])
        self.assertIsNone(observe([OLD],baseline([OLD]),NOW))
    def test_new(self):
        r=observe([NEW,OLD],baseline([OLD]),NOW)
        self.assertEqual(r["candidates"][0]["status"],"NEW_LEDGER_OBSERVATION")
        self.assertEqual(r["candidates"][0]["human_motive"],"UNKNOWN")
    def test_edit_and_duplicate(self):
        self.assertEqual(observe([NEW],baseline([OLD]),NOW)["status"],"CORRECTION_REVIEW_REQUIRED")
        self.assertEqual(observe([OLD,OLD],baseline([OLD]),NOW)["candidates"][0]["status"],"AMBIGUOUS_NOT_ELIGIBLE")
    def test_late(self):
        self.assertEqual(observe([OLD],baseline([]),NOW)["candidates"][0]["status"],"LATE_RECORDED_NOT_PROSPECTIVE")
    def test_future(self):
        with self.assertRaises(ValueError): observe([{**NEW,"date":"2026-12-10"}],baseline([]),NOW)
    def test_proxy(self):
        a={"status":"RECORDED_AUTOMATED_RECONCILED","holdings":[{"id":"QQQ","currency":"USD","value":3200,"native_price":100,"fx_rate":32}],"cash":6800,"nav":10000}
        r=weight_proxy(a,NEW)
        self.assertEqual(r["status"],"PRIOR_MARK_WEIGHT_SCENARIO_ONLY")
        self.assertAlmostEqual(r["delta_weight_pp"]["QQQ"],32)
        self.assertIsNone(r["var95"])
        self.assertEqual(weight_proxy(a,{**NEW,"ticker":"NEW"})["status"],"UNAVAILABLE")
        self.assertEqual(weight_proxy(a,{**NEW,"totalCashFlow":-9999})["status"],"UNAVAILABLE")
if __name__=="__main__": unittest.main()

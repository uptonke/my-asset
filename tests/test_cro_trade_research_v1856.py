import sys
import unittest
from datetime import date
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_trade_research_v1856 import eligible,evidence,bps,gross_path,window
from cro_trade_detection_v185 import digest
class TestTradeResearch(unittest.TestCase):
    def test_invalidations(self):
        row={"type":"buy"};k=digest(row);c={"candidate_id":k,"status":"NEW_LEDGER_OBSERVATION"}
        base={"revision":1,"counts":{},"candidates":[]}
        second={"revision":2,"counts":{k:1},"candidates":[c]}
        self.assertEqual(set(eligible([second,base],[row])),{(2,k)})
        third={"revision":3,"counts":{},"candidates":[]}
        fourth={"revision":4,"counts":{k:1},"candidates":[]}
        self.assertEqual(eligible([fourth,third,second,base],[row]),{})
        with self.assertRaises(ValueError):eligible([second,base],[])
    def test_evidence_and_registration(self):
        self.assertEqual(evidence({"risk":{"delta":{"cash_pct":-2,"usd_capital_sleeve_pct":float("nan")}}}),[["TRADE_CASH_DELTA","REBALANCE","Prior-mark cash weight change",-2,"pp"]])
        self.assertEqual(sum(bps({"A":33.333333,"B":66.666667}).values()),10000)
        self.assertEqual(window("2026-12-09T15:00:00Z",1),(date(2026,12,12),date(2026,12,19)))
    def test_gross_path(self):
        spec={"assets":[{"id":"A","baseline_bps":5000,"alternative_bps":8000},{"id":"CASH_TWD","baseline_bps":5000,"alternative_bps":2000}]}
        def week(s,a,e):
            return {"status":"ARCHIVED_PROXY_RESEARCH_ONLY","rows":[{"id":"A","local_total_return":.1,"fx_return":0},{"id":"CASH_TWD","local_total_return":0,"fx_return":0}],"anchorMarks":[{"id":"A","provider_symbol":"A"}],"receipts":[{"end":str(e)}]}
        out=gross_path(spec,date(2026,12,12),date(2026,12,26),week)
        self.assertAlmostEqual(out["incremental_gross_pp"],6.3)
        self.assertIsNone(out["net_incremental_pp"])
        self.assertEqual(gross_path(spec,date(2026,12,12),date(2026,12,26),lambda *x:{"status":"UNAVAILABLE"})["status"],"UNAVAILABLE")
if __name__=="__main__":unittest.main()

import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from agent_evidence_sources_v190 import build_inputs,preview_coverage
from performance_ops_v108 import source_hash
from agent_research_telemetry_v1861 import health_payload

class EvidenceSources(unittest.TestCase):
    def setUp(self):
        from build_performance_attribution import ENGINE_VERSION
        self.now=datetime(2026,12,6,12,tzinfo=timezone.utc)
        self.date="2026-12-05"
        self.anchor={"status":"RECORDED_AUTOMATED_RECONCILED","nav":110,"cash":20,"captured_at":"2026-12-05T12:00:00Z","holdings":[{"id":"AAA","value":90}]}
        hist=[{"date":"2026-11-28","assets":100},{"date":self.date,"assets":110}]
        ledger=[{"date":"2026-12-01","type":"deposit","totalCashFlow":5}]
        self.row={"history_data":hist,"ledger_data":ledger}
        self.payload={"history":hist,"ledger":ledger,"rfPct":1.5}
        self.server={"facts":{"EFF_SHARPE":.5,"EFF_VOL":15,"TAIL_JES":-25},"provenance":{"last_nav":self.date},"coverage":{}}
        self.row["performance_attribution"]={"version":"v1.0","engine_version":ENGINE_VERSION,
            "execution_permission":False,"generated_at":"2026-12-06T00:00:00Z","nav_as_of":self.date,
            "history_count":2,"ledger_count":1,"production_diagnostics":{"source_fingerprint":source_hash(self.row)},
            "nav_change_attribution":{"version":"v4.7.6","execution_permission":False,"windows":{"1W":{
                "status":"RESEARCH_ONLY","start":"2026-11-28","end":self.date,"start_nav_twd":100,"end_nav_twd":110,
                "nav_change_twd":10,"actual_pnl_twd":5,"components_twd":{"net_external_flow_twd":5,"unexplained_twd":0,"price_twd":5}}}}}
    def build(self):
        return build_inputs(self.row,self.anchor,self.date,self.now,self.server,self.payload)
    def test_sources(self):
        r,p=self.build()
        self.assertEqual(r["PORT_NAV"]["value"],110)
        self.assertEqual(r["HOLD_COUNT"]["value"],1)
        self.assertEqual(r["LEDG_NET_EXTERNAL"]["value"],5)
        self.assertEqual(r["ATTR_ACTUAL_PNL"]["value"],5)
        self.assertEqual(r["ATTR_UNEXPLAINED"]["value"],0)
        self.assertNotIn("TAIL_JES",r)
        self.assertNotEqual(p["PORT_NAV"]["source_sha256"],p["EFF_SHARPE"]["source_sha256"])
        self.assertEqual(p["PORT_NAV"]["generated_at"],"2026-12-05T12:00:00.000Z")
    def test_stale_or_mismatch(self):
        report=self.row["performance_attribution"]
        report["ops_metadata"]={"base_generated_at":"2026-11-20T00:00:00Z"}
        self.assertNotIn("ATTR_ACTUAL_PNL",self.build()[0])
        del report["ops_metadata"]
        report["production_diagnostics"]["source_fingerprint"]="wrong"
        self.assertNotIn("ATTR_ACTUAL_PNL",self.build()[0])
    def test_identity_and_receipts(self):
        self.row["performance_attribution"]["nav_change_attribution"]["windows"]["1W"]["actual_pnl_twd"]=6
        self.assertNotIn("ATTR_ACTUAL_PNL",self.build()[0])
        self.server["facts"]["XRAY_USD"]=50
        self.server["coverage"]["XRAY"]="RECEIPTED_HOLDINGS_EX_CASH"
        self.assertNotIn("XRAY_USD",self.build()[0])
    def test_coverage_telemetry(self):
        coverage=preview_coverage(self.row,self.anchor,self.date,self.now,self.server,self.payload)
        self.assertEqual(len(coverage),14)
        ctx={"nav_date":self.date,"verified_contiguous_weeks":1,"cross_module_preview":coverage}
        out=health_payload(ctx,"ELIGIBLE")
        self.assertEqual(out["cross_module_preview"]["PORT"]["candidates"],2)
        self.assertNotIn("value",out["cross_module_preview"]["PORT"])
        # Reproduce the exact child JSON -> parent health_payload round trip.
        import json
        raw=json.loads(json.dumps(out))
        restored=health_payload({**raw,"verified_contiguous_weeks":raw["verified_weeks"]},raw["gate"])
        self.assertEqual(restored["cross_module_preview"],out["cross_module_preview"])
        self.assertNotIn("cross_module_preview_error",restored)
        raw["cross_module_preview"]["PORT"]["candidates"]=999
        invalid=health_payload({**raw,"verified_contiguous_weeks":raw["verified_weeks"]},raw["gate"])
        self.assertEqual(invalid["cross_module_preview_error"],"PREVIEW_BLOCKED")
        self.assertNotIn("cross_module_preview",invalid)
        coverage.append(coverage[0])
        self.assertEqual(health_payload(ctx,"ELIGIBLE")["cross_module_preview_error"],"PREVIEW_BLOCKED")
        coverage.pop()
        coverage[0]["candidates"]=999
        self.assertEqual(health_payload(ctx,"ELIGIBLE")["cross_module_preview_error"],"PREVIEW_BLOCKED")
if __name__=="__main__":unittest.main()

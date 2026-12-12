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
    def test_telemetry_budget(self):
        from agent_research_telemetry_v1861 import budget_health,health_bytes,HEALTH_BUDGET
        coverage=preview_coverage(self.row,self.anchor,self.date,self.now,self.server,self.payload)
        sha="a"*64
        keys=("REBALANCE","MONTE_CARLO","JUMP_STRESS","MC_PARITY","MC_PROMOTION","JUMP_PROMOTION","MC_REDUCER","JUMP_PARITY","MC_ALLOC_SHADOW","MC_ALLOC_PENALTY_SHADOW")
        ctx={"nav_date":self.date,"verified_contiguous_weeks":1,"cross_module_preview":coverage,
             "policy_mc_candidates":{k:{"status":"BLOCKED","reason":"OPTIMIZER_PENALTY_SOURCE_OR_REPLAY_UNAVAILABLE","input_sha256":sha,"result_sha256":sha,"sample_weeks":104} for k in keys},
             "source_diagnostics":{k:["PORTFOLIO_SOURCE_HASH_MISMATCH"]*12 for k in ("XRAY","TAIL","EVT","CRISIS","REBALANCE","ETF_LOOKTHROUGH","JUMP_STRESS","COMMON_WEEKLY_ALPHA","RETURN","EFFICIENCY")}}
        full=health_payload(ctx,"ELIGIBLE")
        self.assertGreater(health_bytes(full),4096)
        bounded=budget_health(full)
        self.assertLessEqual(health_bytes(bounded),HEALTH_BUDGET)
        self.assertEqual(bounded["cross_module_preview"],full["cross_module_preview"])
        self.assertEqual(set(bounded["policy_mc_candidates"]),set(keys))
        for key in keys:
            self.assertEqual(bounded["policy_mc_candidates"][key]["status"],full["policy_mc_candidates"][key]["status"])
            self.assertEqual(bounded["policy_mc_candidates"][key]["reason"],full["policy_mc_candidates"][key]["reason"])
            self.assertNotIn("input_sha256",bounded["policy_mc_candidates"][key])
            self.assertIn("input_sha256",full["policy_mc_candidates"][key])
        self.assertIn("health_compaction",bounded)
        small={"nav_date":self.date}
        self.assertEqual(budget_health(small),small)
        self.assertEqual(budget_health(bounded),bounded)
    def test_v191_comparison_and_critical_hash(self):
        import json
        from agent_research_telemetry_v1861 import budget_health,health_bytes,HEALTH_BUDGET
        self.server["rows"]=[["EFF_SHARPE","EFFICIENCY","Sharpe",.5,""]]
        self.server["rule_focus_ids"]=["EFF_SHARPE"]
        comparison={}
        coverage=preview_coverage(self.row,self.anchor,self.date,self.now,self.server,self.payload,comparison_out=comparison)
        self.assertEqual(comparison["matched_count"],1)
        self.assertEqual(comparison["legacy_focus"],["EFF_SHARPE"])
        ctx={"nav_date":self.date,"verified_contiguous_weeks":1,"cross_module_preview":coverage,"cro_review_preview":comparison}
        sha="a"*64
        ctx["policy_mc_candidates"]={"MC_ALLOC_PENALTY_SHADOW":{"status":"RESEARCH_ONLY","reason":"OPTIMIZER_PENALTY_REPLAY_MATCH","result_sha256":sha,"input_sha256":sha}}
        for k in ("MONTE_CARLO","MC_PARITY","JUMP_STRESS","MC_REDUCER","JUMP_PARITY"):
            ctx["policy_mc_candidates"][k]={"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","input_sha256":sha,"result_sha256":sha,"sample_weeks":69}
        ctx["source_diagnostics"]={k:["PORTFOLIO_SOURCE_HASH_MISMATCH"]*12 for k in ("XRAY","TAIL","EVT","CRISIS","REBALANCE","ETF_LOOKTHROUGH","JUMP_STRESS","COMMON_WEEKLY_ALPHA","RETURN","EFFICIENCY")}
        full=health_payload(ctx,"ELIGIBLE")
        raw=json.loads(json.dumps(full))
        restored=health_payload({**raw,"verified_contiguous_weeks":raw["verified_weeks"]},raw["gate"])
        self.assertEqual(restored["cro_review_preview"],comparison)
        bounded=budget_health(restored)
        self.assertLessEqual(health_bytes(bounded),HEALTH_BUDGET)
        self.assertEqual(bounded["cro_review_preview"],comparison)
        self.assertEqual(bounded["policy_mc_candidates"]["MC_ALLOC_PENALTY_SHADOW"]["result_sha256"],sha)
        self.assertNotIn("input_sha256",bounded["policy_mc_candidates"]["MC_ALLOC_PENALTY_SHADOW"])
        self.assertEqual(bounded["cross_module_preview"],full["cross_module_preview"])
        invalid={**comparison,"review_focus":["FAKE"],"focus_count":1}
        self.assertEqual(health_payload({**ctx,"cro_review_preview":invalid},"ELIGIBLE")["cro_review_preview_error"],"PREVIEW_BLOCKED")
    def test_detail_split_and_numeric_focus(self):
        import json
        from agent_research_telemetry_v1861 import split_health,health_bytes
        self.server["rows"]=[["EFF_SHARPE","EFFICIENCY","Sharpe",.5,""]]
        self.server["rule_focus_ids"]=["EFF_SHARPE"]
        comparison={};selection={}
        coverage=preview_coverage(self.row,self.anchor,self.date,self.now,self.server,self.payload,comparison_out=comparison,selection_out=selection)
        ctx={"nav_date":self.date,"verified_contiguous_weeks":1,"cross_module_preview":coverage,"cro_review_preview":comparison,"cro_selection_preview":selection}
        sha="b"*64
        ctx["policy_mc_candidates"]={k:{"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","input_sha256":sha,"result_sha256":sha,"sample_weeks":69} for k in ("MONTE_CARLO","MC_PARITY","JUMP_STRESS","MC_REDUCER","JUMP_PARITY")}
        ctx["source_diagnostics"]={k:["PORTFOLIO_SOURCE_HASH_MISMATCH"]*12 for k in ("XRAY","TAIL","EVT","CRISIS","REBALANCE","ETF_LOOKTHROUGH","JUMP_STRESS","COMMON_WEEKLY_ALPHA","RETURN","EFFICIENCY")}
        full=health_payload(ctx,"ELIGIBLE")
        raw=json.loads(json.dumps(full))
        restored=health_payload({**raw,"verified_contiguous_weeks":raw["verified_weeks"]},raw["gate"])
        self.assertEqual(restored["cro_selection_preview"],selection)
        summary,detail=split_health(restored)
        self.assertLessEqual(health_bytes(summary),4000)
        self.assertLessEqual(health_bytes(detail),16000)
        self.assertEqual(detail["selection"]["legacy_details"][0]["value"],.5)
        self.assertEqual(detail["health"]["policy_mc_candidates"],full["policy_mc_candidates"])
        self.assertEqual(detail["health"]["source_diagnostics"],full["source_diagnostics"])
        self.assertNotIn("cro_selection_preview",summary)
        invalid={**selection,"provider_permission":True}
        self.assertEqual(health_payload({**ctx,"cro_selection_preview":invalid},"ELIGIBLE")["cro_selection_preview_error"],"PREVIEW_BLOCKED")
    def test_statistical_governance_receipt_sanitizer(self):
        from agent_research_telemetry_v1861 import sanitize_statistical_governance
        from copy import deepcopy
        row={"id":"EFF_SHARPE","sample_count":2,"minimum":52,"status":"DIAGNOSTIC_ONLY","reason":"INSUFFICIENT_SAMPLE","annualized":True,"uncertainty":"INSUFFICIENT_OR_UNVERIFIED","value":-33.7,"unit":""}
        review={"legacy_focus":["EFF_SHARPE"],"review_focus":[]}
        g={"version":"CRO_STATISTICAL_GOVERNANCE_V192","rows":[row],"legacy_focus_eligible":[],"prior_review_focus":["EFF_SHARPE"],"governed_review_focus":[]}
        self.assertEqual(sanitize_statistical_governance(g,review),g)
        bad=deepcopy(g);bad["rows"][0]["minimum"]=2
        self.assertIsNone(sanitize_statistical_governance(bad,review))
        bad=deepcopy(g);bad["governed_review_focus"]=["EFF_SHARPE"]
        self.assertIsNone(sanitize_statistical_governance(bad,{"legacy_focus":["EFF_SHARPE"],"review_focus":["EFF_SHARPE"]}))
if __name__=="__main__":unittest.main()

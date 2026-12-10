import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_governed_evidence_v18610 import apply_policy_version, compare_published, governed_check, MODELS
from cro_policy_mc_binding_v1869 import Blocked, rebalance_input
from test_cro_policy_mc_binding_v1869 import fixture,NOW,NAV

class GovernedTests(unittest.TestCase):
    def test_version_revocation_and_target_change(self):
        row,anchor=fixture()
        with self.assertRaisesRegex(Blocked,"REBALANCE_APPROVAL_MISSING"):apply_policy_version(row,None)
        with self.assertRaisesRegex(Blocked,"REBALANCE_APPROVAL_MISSING"):apply_policy_version(row,{"action":"REVOKE"})
        old=row["settings"]["cro_rebalance_policy_v1869"]
        meta=row["stock_meta"]["__portfolio_rebalance__"]
        keys=("target_weights_pct","cash_target_weight_pct","target_weight_source","target_source_generated_at","target_source_mode")
        record={"id":7,"action":"APPROVE","created_at":old["approved_at"],"policy":{**old,"target":{k:copy.deepcopy(meta[k]) for k in keys}}}
        approved=apply_policy_version(row,record)
        self.assertEqual(approved["settings"]["cro_rebalance_policy_v1869"]["policy_revision"],"7")
        with patch.dict("os.environ",{"AGENT_SHADOW_COST_BPS":"0"}):
            self.assertEqual(rebalance_input(approved,anchor,NOW)["targetCashPct"],10)
            late=copy.deepcopy(record);late["created_at"]="2026-12-06T00:00:00Z"
            with self.assertRaisesRegex(Blocked,"REBALANCE_APPROVAL_TIME_INVALID"):
                rebalance_input(apply_policy_version(row,late),anchor,NOW)
        changed=copy.deepcopy(row);changed["stock_meta"]["__portfolio_rebalance__"]["target_weights_pct"]={"A":50,"SHY":40}
        with self.assertRaisesRegex(Blocked,"REBALANCE_TARGET_HASH_MISMATCH"):apply_policy_version(changed,record)
        self.assertEqual(row["settings"]["cro_rebalance_policy_v1869"],old)
    def test_same_input_report_numeric_comparison(self):
        panel={"timestamps":[NAV]}
        sim={"version":"MC 2.4","input_sha256":"a"*64,"as_of":NAV,"sample_weeks":69,"minimum_weeks":52,"asset_count":2,"cash_weight":.1,"horizon_weeks":13,"simulation_count":20000,"seed":42,"numpy_version":"2.2.6","scipy_version":"1.13.1","shrinkage":.2,"student_df":5.,"basis":"TEST","drift":"TEST","execution_permission":False,"models":{k:{"status":"RESEARCH_ONLY","tail":{"0.95":{"var_loss":.1,"es_loss":.2}}} for k in MODELS}}
        assets=["A","SHY"];w=[.7,.2]
        report={"research_only":True,"execution_permission":False,"source":{"panel_sha256":hashlib.sha256(json.dumps(panel,sort_keys=True,allow_nan=False).encode()).hexdigest()},"simulation":{**copy.deepcopy(sim),"ordered_assets":assets,"ordered_weights":w}}
        parent={"agent_mc_reference_v18610":report};candidate={"mc":sim}
        self.assertTrue(all(compare_published(parent,panel,candidate,assets,w).values()))
        report["simulation"]["models"]["JUMP_STRESS"]["tail"]["0.95"]["es_loss"]+=.01
        checks=compare_published(parent,panel,candidate,assets,w)
        self.assertTrue(checks["NORMAL_SHRINK"]);self.assertFalse(checks["JUMP_STRESS"])
        report["simulation"]["seed"]=43
        with self.assertRaisesRegex(Blocked,"MC_PUBLISHED_INPUT_MISMATCH"):compare_published(parent,panel,candidate,assets,w)
        with self.assertRaisesRegex(Blocked,"MC_PUBLISHED_PANEL_MISMATCH"):compare_published(parent,{},candidate,assets,w)
    def test_numpy_to_js_real_path_reduction(self):
        import numpy as np
        from datetime import date,timedelta
        from monte_carlo_research import simulate
        from cro_governed_evidence_v18610 import reference_audit_sink
        dates=[str(date.fromisoformat(NAV)-timedelta(weeks=i)) for i in reversed(range(60))]
        r=np.random.default_rng(7).normal(.001,.02,(60,2))
        opts=dict(models=MODELS,minimum=52,horizon=13,n_sims=20000,seed=42,jump_specs=[[1,-.1,.05],[.4,-.03,.02]])
        audit={}
        actual=simulate(dates,r,[.7,.2],NAV,**opts,audit_sink=reference_audit_sink(audit))
        expected=simulate(dates,r,[.7,.2],NAV,**opts)
        self.assertEqual(actual,expected)
        self.assertEqual(set(audit),set(MODELS))
        self.assertTrue(all(audit[k]["full_reducer_match"] for k in MODELS))
        self.assertTrue(all(len(audit[k]["witness"]["shocks"])==13 for k in MODELS))
    def test_unavailable_policy_does_not_admit_evidence(self):
        row,anchor=fixture()
        with patch("cro_governed_evidence_v18610.read_policy",side_effect=Blocked("POLICY_VERSION_READ_UNAVAILABLE")),patch("cro_governed_evidence_v18610.private_mc_detail",side_effect=Blocked("MC_PRIVATE_DETAIL_UNAVAILABLE")):
            out=governed_check(row,anchor,NAV,NOW)
        self.assertEqual(out["REBALANCE"]["reason"],"POLICY_VERSION_READ_UNAVAILABLE")
        self.assertEqual(out["MC_PROMOTION"]["status"],"BLOCKED")
        self.assertEqual(out["JUMP_PROMOTION"]["status"],"BLOCKED")
        from agent_research_telemetry_v1861 import health_payload
        saved=health_payload({"nav_date":NAV,"verified_contiguous_weeks":1,"coverage":{},"policy_mc_candidates":out},"SKIPPED_OUTSIDE_WINDOW")
        self.assertEqual(saved["policy_mc_candidates"],out)

if __name__=="__main__":unittest.main()

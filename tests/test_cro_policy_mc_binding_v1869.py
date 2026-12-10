import copy
import os
import sys
import unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import cro_policy_mc_binding_v1869 as binding

NOW=datetime(2026,12,10,tzinfo=timezone.utc)
NAV="2026-12-05"

def fixture():
    a={"status":"RECORDED_AUTOMATED_RECONCILED","captured_at":"2026-12-05T10:00:00Z","nav":100,"cash":10,"holdings":[{"id":"A","currency":"USD","value":70,"provider_symbol":"A"},{"id":"SHY","currency":"USD","value":20,"provider_symbol":"SHY"}]}
    t={"target_weights_pct":{"A":60,"SHY":30},"cash_target_weight_pct":10,"target_weight_source":"dual_blend_cloud_target_and_v105_native_target","target_source_generated_at":"2026-12-04T00:00:00Z","target_source_mode":"explicit_test"}
    approval={"version":"CRO_REBALANCE_RESEARCH_V1","approval_status":"APPROVED_RESEARCH_ONLY","target_sha256":binding.digest(t),"approved_at":"2026-12-04T01:00:00Z","expires_at":"2026-12-20T00:00:00Z","band_pp":3,"cost_bps":0,"max_one_way_turnover_pct":20,"buffer_floor_pct":5,"buffer_tickers":["BOXX","SHY"],"add_disabled":False}
    row={"settings":{"liquidityBufferRatio":5,"cro_rebalance_policy_v1869":approval},"stock_meta":{"__portfolio_rebalance__":{**t,"target_vector_complete":True,"target_sync_status":"COMPLETE_DELEGATED_TARGET_SYNCED"}}}
    return row,a

class PolicyTests(unittest.TestCase):
    @patch.dict(os.environ,{"AGENT_SHADOW_COST_BPS":"0"})
    def test_approved_policy_and_fail_closed(self):
        row,a=fixture()
        inp=binding.rebalance_input(row,a,NOW)
        self.assertEqual(inp["currentBufferPct"],20)
        self.assertEqual(inp["targetCashPct"],10)
        self.assertEqual(binding.rebalance_candidate(row,a,NOW)["status"],"CANDIDATE_PASS")
        bad=copy.deepcopy(row);bad["settings"].pop("cro_rebalance_policy_v1869")
        with self.assertRaisesRegex(binding.Blocked,"REBALANCE_APPROVAL_MISSING"):
            binding.rebalance_input(bad,a,NOW)
        bad=copy.deepcopy(row);bad["stock_meta"]["__portfolio_rebalance__"]["target_weights_pct"]={"A":50,"SHY":40}
        with self.assertRaisesRegex(binding.Blocked,"REBALANCE_TARGET_HASH_MISMATCH"):
            binding.rebalance_input(bad,a,NOW)
        bad=copy.deepcopy(row);bad["settings"]["liquidityBufferRatio"]=6
        with self.assertRaisesRegex(binding.Blocked,"REBALANCE_BUFFER_POLICY_MISMATCH"):
            binding.rebalance_input(bad,a,NOW)
        bad=copy.deepcopy(row);bad["settings"]["cro_rebalance_policy_v1869"]["approved_at"]="2026-12-06T00:00:00Z"
        with self.assertRaisesRegex(binding.Blocked,"REBALANCE_APPROVAL_TIME_INVALID"):
            binding.rebalance_input(bad,a,NOW)
        bad=copy.deepcopy(row);bad["settings"]["cro_rebalance_policy_v1869"]["cost_bps"]=1
        with self.assertRaisesRegex(binding.Blocked,"REBALANCE_COST_POLICY_MISMATCH"):
            binding.rebalance_input(bad,a,NOW)

    def test_telemetry_does_not_publish_private_payload(self):
        from agent_research_telemetry_v1861 import health_payload
        ctx={"nav_date":NAV,"verified_contiguous_weeks":1,"coverage":{},"policy_mc_candidates":{"MONTE_CARLO":{"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","sample_weeks":60,"input_sha256":"a"*64,"result_sha256":"b"*64,"raw_data":["private"]},"JUMP_STRESS":{"status":"BLOCKED","reason":"private data"},"unknown":{"status":"BLOCKED","reason":"MC_MODEL_UNAVAILABLE"}}}
        h=health_payload(ctx,"SKIPPED_OUTSIDE_WINDOW")
        self.assertEqual(h["policy_mc_candidates"],{"MONTE_CARLO":{"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","sample_weeks":60,"input_sha256":"a"*64,"result_sha256":"b"*64}})

class NumericalTests(unittest.TestCase):
    def test_mc_anchor_and_seeded_replay(self):
        import numpy as np
        from monte_carlo_acceptance import CASH
        _,anchor=fixture()
        dates=[str(date.fromisoformat(NAV)-timedelta(weeks=i)) for i in reversed(range(60))]
        r=np.random.default_rng(7).normal(.001,.02,(60,2))
        assets=[{"asset_id":"asset:"+t+":USD","ticker":t,"kind":"asset","provider_symbol":t,"identity_status":"VERIFIED_PROVIDER_ID","currency":"USD"} for t in ("A","SHY")]
        panel={"timestamps":dates,"observed_at":"2026-12-05T12:00:00Z","assets":assets,"columns":["asset_id","timestamp","twd_total_return_proxy"],"rows":[[a["asset_id"],d,float(r[i,j])] for i,d in enumerate(dates) for j,a in enumerate(assets)]}
        holdings=[{"ticker":t,"currency":"USD","bucket":"us_equity","weight":w,"market_value_twd":w*100,"instrument_id":t} for t,w in (("A",.7),("SHY",.2))]
        holdings.append({"ticker":CASH,"currency":"TWD","bucket":"cash","weight":.1,"market_value_twd":10})
        parent={"execution_permission":False,"nav_as_of":NAV,"generated_at":"2026-12-05T12:00:00Z","portfolio_risk":{"exposure":{"as_of":NAV,"basis":"VALID_AUTOMATED_CAPTURE","holdings":holdings,"model_nav_twd":100,"nav_gap_pct":0,"warnings":[]}}}
        detail={"research_only":True,"execution_permission":False,"status":"RESEARCH_ONLY","panel":panel}
        # This fixture isolates binding gates; the full production validator remains unchanged.
        with patch.dict(sys.modules,{"econometrics_panel":SimpleNamespace(validate_panel=lambda p:None)}):
            result=binding.mc_candidate(parent,detail,anchor,NAV,NOW)
            self.assertEqual(result["sample_weeks"],60)
            self.assertEqual(result["mc"]["seed"],42)
            self.assertFalse(result["execution_permission"])
            self.assertIn("legacy_jump",result)
            self.assertEqual(result,binding.mc_candidate(parent,detail,anchor,NAV,NOW))
            self.assertLessEqual(result["legacy_jump"]["jd_es95"],result["legacy_jump"]["jd_var95"])
            bad=copy.deepcopy(anchor);bad["holdings"][0]["provider_symbol"]="WRONG"
            with self.assertRaisesRegex(binding.Blocked,"MC_ANCHOR_VALUE_MISMATCH"):
                binding.mc_inputs(parent,detail,bad,NAV,NOW)
            bad=copy.deepcopy(parent);bad["nav_as_of"]="2026-11-28"
            with self.assertRaisesRegex(binding.Blocked,"MC_NAV_DATE_MISMATCH"):
                binding.mc_inputs(bad,detail,anchor,NAV,NOW)

if __name__=="__main__":unittest.main()

import sys
import unittest
from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_risk_receipts_v183 import *
class Receipts(unittest.TestCase):
    def fixture(self):
        now=datetime(2026,12,12,8,tzinfo=timezone.utc)
        a={"status":"RECORDED_AUTOMATED_RECONCILED","holdings":[{"id":"QQQ","currency":"USD","value":100,"native_price":10,"fx_rate":10,"provider_symbol":"QQQ"},{"id":"0050","currency":"TWD","value":100,"native_price":100,"fx_rate":1,"provider_symbol":"0050.TW"}]}
        mi={s:{"first":"2025-01-01","last":"2026-12-11","n":100,"sha256":"a"*64} for s in ("QQQ","0050.TW")}
        x={"pca":{"pc1_explained":60},"fx":{"net_fx_exposure_pct":50},"mrc_table":[{"ticker":"QQQ","yf_ticker":"QQQ","weight_pct":50},{"ticker":"0050","yf_ticker":"0050.TW","weight_pct":50}],"basis":{"material_position_values_twd":{"QQQ":100,"0050":100},"total_holding_value_twd":200,"model_total_value_twd":200},"cro_valuation_inputs":{"QQQ":{"value_twd":100,"native_price":10,"fx_rate":10,"currency":"USD","symbol":"QQQ"},"0050":{"value_twd":100,"native_price":100,"fx_rate":1,"currency":"TWD","symbol":"0050.TW"}},"cro_market_inputs":mi}
        row={"ledger_data":[],"stock_meta":{},"settings":{},"chaos_meta":{"xray_meta":x}}
        def seal(kind,p,**kw):return {**make_receipt(kind,p,**kw),"observed_at":now.isoformat()}
        x["cro_receipt"]=seal("XRAY",xray_core(x),portfolio_source_sha256=portfolio_source(row))
        xh=digest(xray_core(x))
        l={"status":"available_official","loaded_funds":["QQQ"],"missing_funds":[],"stale_funds":[],"fund_coverage":{"QQQ":{"as_of":"2026-12-11"}}}
        l["cro_receipt"]=seal("ETF_LOOKTHROUGH",l,xray_sha256=xh,snapshot_sha256={"QQQ":"b"*64});x["lookthrough_overlap"]=l
        t={"benchmark":"SPY","historical_horizon_weeks":13,"historical_var95_horizon":-5,"historical_es95_horizon":-8,"empirical_refresh":{"requested_weight_pct":100,"available_weight_pct":100,"cro_market_inputs":{**mi,"SPY":mi["QQQ"]},"sample_end":"2026-12-11"}}
        t["cro_empirical_receipt"]=seal("EMPIRICAL_TAIL",tail_core(t),xray_sha256=xh);row["chaos_meta"]["tail_meta"]=t
        e={"status":"available","return_frequency":"daily","horizon_days":1,"var95_pct":-1,"es95_pct":-2,"available_weight_pct":100,"cro_market_inputs":mi,"sample_end":"2026-12-11"}
        e["cro_receipt"]=seal("EVT",e,xray_sha256=xh);row["chaos_meta"]["evt_robustness"]=e
        return row,a,now
    def test_gates(self):
        row,a,now=self.fixture()
        result=select_bound_risk(row,a,"2026-12-12",now)
        self.assertEqual(set(result["modules"]),{"xray","lookthrough","tail","evt"})
        self.assertEqual(result["coverage"]["JUMP_STRESS"],"UNAVAILABLE_UNBOUND_SOURCE")
        copy=deepcopy(row);copy["chaos_meta"]["tail_meta"]["historical_es95_horizon"]=-9
        self.assertNotIn("tail",select_bound_risk(copy,a,"2026-12-12",now)["modules"])
        copy=deepcopy(row);copy["settings"]["exchangeRate"]=11
        self.assertFalse(select_bound_risk(copy,a,"2026-12-12",now)["modules"])
        copy=deepcopy(a);copy["holdings"][0]["native_price"]=11
        self.assertFalse(select_bound_risk(row,copy,"2026-12-12",now)["modules"])
        self.assertFalse(select_bound_risk(row,a,"2026-12-10",now)["modules"])
        self.assertFalse(select_bound_risk(row,a,"2026-12-12",now-timedelta(seconds=1))["modules"])
        self.assertFalse(select_bound_risk(row,a,"2026-12-12",now+timedelta(days=8))["modules"])
        copy=deepcopy(row);del copy["chaos_meta"]["xray_meta"]["cro_receipt"]
        self.assertFalse(select_bound_risk(copy,a,"2026-12-12",now)["modules"])
    def test_hash_numeric_roundtrip(self):
        self.assertEqual(digest({"a":1.0,"b":2}),digest({"b":2.0,"a":1}))

    def test_diagnostics_do_not_promote_bad_sources(self):
        row,a,now=self.fixture()
        x=row["chaos_meta"]["xray_meta"]
        x["cro_market_inputs"]["QQQ"]["last"]="2026-12-13"
        x["cro_receipt"]["payload_sha256"]=digest(xray_core(x))
        r=select_bound_risk(row,a,"2026-12-12",now)
        self.assertFalse(r["modules"])
        self.assertIn("MARKET_AFTER_NAV",r["diagnostics"]["XRAY"])
        self.assertEqual(r["diagnostics"]["ETF_LOOKTHROUGH"],["UPSTREAM_XRAY_BLOCKED"])
        self.assertIn("APPROVED_POLICY_BINDING_NOT_IMPLEMENTED",r["diagnostics"]["REBALANCE"])
        self.assertIn("CRO_STRESS_BINDING_NOT_IMPLEMENTED",r["diagnostics"]["JUMP_STRESS"])
        row,a,now=self.fixture()
        row["settings"]["exchangeRate"]=11
        r=select_bound_risk(row,a,"2026-12-12",now)
        self.assertIn("PORTFOLIO_SOURCE_HASH_MISMATCH",r["diagnostics"]["XRAY"])
        row,a,now=self.fixture()
        row["chaos_meta"]["evt_robustness"]["es95_pct"]=-3
        r=select_bound_risk(row,a,"2026-12-12",now)
        self.assertIn("xray",r["modules"])
        self.assertNotIn("evt",r["modules"])
        self.assertIn("PAYLOAD_HASH_MISMATCH",r["diagnostics"]["EVT"])

    def test_candidate_rejects_stale_or_unverified_anchor_before_network(self):
        from cro_anchor_risk_refresh_v1866 import refresh_anchor_candidate
        row,a,now=self.fixture()
        with self.assertRaisesRegex(ValueError,"FRESH_ANCHOR_REQUIRED"):
            refresh_anchor_candidate(row,a,"2026-12-05",now)
        with self.assertRaisesRegex(ValueError,"ANCHOR_UNVERIFIED"):
            refresh_anchor_candidate(row,{},"2026-12-12",now)

    def test_missing_capture_reason_is_not_reconciliation_failure(self):
        from publish_cro_counterfactual_v1710 import read_anchor
        from datetime import date
        anchor=date(2026,11,21)
        row={"history_data":[{"date":str(anchor),"assets":100}]}
        self.assertEqual(read_anchor(row,anchor),{"status":"UNAVAILABLE","reason":"ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED"})
        self.assertEqual(read_anchor({"history_data":[]},anchor)["reason"],"ANCHOR_NAV_MISSING_OR_DUPLICATE")

    def test_legacy_jump_conditional_replay_preserves_original_results(self):
        import numpy as np
        from cro_legacy_jump_v18610 import simulate_jump_diffusion_tail
        from cro_governed_evidence_v18610 import legacy_audit_sink
        sample=np.linspace(-.05,.06,52)
        args=(sample,["QQQ","BTC-USD"],{"QQQ":.7,"BTC-USD":.3},{"BTC-USD":{"category":"加密貨幣"}})
        original=simulate_jump_diffusion_tail(*args)
        evidence={}
        audited=simulate_jump_diffusion_tail(*args,audit_sink=legacy_audit_sink(evidence))
        self.assertEqual(original,audited)
        self.assertTrue(evidence.get("full_path_match"))
        self.assertEqual(len(evidence["terminal"]),8)
        self.assertEqual(len(evidence["witness"]["steps"]),13)
        self.assertTrue(all(len(s["z"])==len(s["jump"])==8 for s in evidence["witness"]["steps"]))

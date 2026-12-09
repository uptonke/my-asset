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

import copy
import sys
import unittest
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import monte_carlo_dcc as dcc
import monte_carlo_dcc_prospective as p


def stamp(s):
    return pd.Timestamp(s,tz="Asia/Taipei")


class ProspectiveTests(unittest.TestCase):
    def sample(self,origin="2026-12-12",ret=.02):
        return {"origin":origin,"weights":{"A":.5,"B":.4},
                "identities":{"A":{"currency":"USD","source":"test"},"B":{"currency":"USD","source":"test"}},
                "returns":{a:{"return":ret,"currency":"USD","source":"test"} for a in ("A","B")},
                "forecasts":{str(h):{m:{str(l):{"var":.04,"es":.06,"forecast_tail_mass":p.N_SIMS*(1-l)}
                    for l in dcc.mc.LEVELS} for m in p.NAMES} for h in p.HORIZONS}}

    def test_lead_does_not_enter_realized_wealth(self):
        v=self.sample()
        lead=self.sample("2026-12-19",ret=.50)
        first=self.sample("2026-12-26",ret=.10)
        by={x["origin"]:x for x in (v,lead,first)}
        loss,reason=p.realized_loss(v,by,1)
        self.assertIsNone(reason)
        self.assertAlmostEqual(loss,-.09)
        first["returns"]["B"]["source"]="changed"
        self.assertEqual(p.realized_loss(v,by,1)[1],"ASSET_RETURN_OR_IDENTITY_UNAVAILABLE")
        self.assertEqual(p.realized_loss(v,{},1)[1],"MISSING_FIRST_VINTAGE_WEEK")

    def test_maturity_counts_missing_without_backfill(self):
        records=[self.sample(),self.sample("2026-12-26")]
        out=p.score_records(records,now=stamp("2026-12-27 09:00"))
        self.assertEqual(out[0]["scheduled_origins"],3)
        self.assertEqual(out[0]["pending"],2)
        self.assertEqual(out[0]["matured"],1)
        self.assertEqual(out[0]["groups"]["NORMAL"]["matched_origins"],1)
        self.assertEqual(out[0]["groups"]["T5"]["matched_status"],"INSUFFICIENT_SCORE_SAMPLE")
        self.assertEqual(out[1]["matured"],0)
        out=p.score_records(records,now=stamp("2027-01-04 09:00"))
        self.assertEqual(out[0]["missing_reasons"]["ORIGIN_NOT_ARCHIVED"],1)
        self.assertIsNone(out[0]["groups"]["NORMAL"]["models"]["S10_CCC_NORMAL"]["levels"]["0.95"]["coverage"])

    def test_partial_forecasts_use_common_intersection(self):
        v=self.sample();del v["forecasts"]["1"]["S40_DCC_T5"]
        first=self.sample("2026-12-26")
        r=p.score_records([v,first],now=stamp("2026-12-27 09:00"))[0]
        self.assertEqual(r["groups"]["T5"]["matched_origins"],0)
        self.assertEqual(r["groups"]["NORMAL"]["matched_origins"],1)
        self.assertEqual(r["missing_reasons"]["INCOMPLETE_FORECASTS"],1)

    def test_capture_and_hash_tampering(self):
        origin=date(2026,12,12)
        dates=[str(origin-timedelta(weeks=i)) for i in reversed(range(104))]
        z=np.random.default_rng(271).normal(size=(104,2));z[:,1]=.6*z[:,0]+.8*z[:,1]
        r=np.expm1(.02*z);w=np.array([.5,.4])
        assets=[{"asset_id":a,"kind":"asset","identity_status":"VERIFIED_PROVIDER_ID",
                 "currency":"USD","source":"test"} for a in ("A","B")]
        panel={"timestamps":dates,"observed_at":"2026-12-13T08:00:00+08:00","assets":assets,
               "columns":["timestamp","asset_id","twd_total_return_proxy"],
               "rows":[[str(origin),"A",.01],[str(origin),"B",.02]]}
        detail={"status":"RESEARCH_ONLY","panel":panel};parent={"nav_as_of":str(origin)}
        inputs=(dates,r,w,[],assets,{"basis":"VALID_AUTOMATED_CAPTURE"})
        with patch.object(p,"validate_panel"),patch("monte_carlo_acceptance.panel_inputs",return_value=inputs),patch.object(p.bt,"cohort",return_value=(dates,r,w,[],assets,[],0.)),patch.object(p,"N_SIMS",1000):
            v=p.capture_payload(parent,detail,now=stamp("2026-12-13 09:00"),commit="a"*40)
            self.assertEqual(v["forecast_status"],"RESEARCH_ONLY")
            self.assertEqual(v["targets"]["1"]["target_end"],"2026-12-26")
            self.assertEqual(v["targets"]["13"]["target_end"],"2027-03-20")
            self.assertEqual(len(v["forecasts"]["1"]),12)
            raw=p.encode(v)
            row={"origin":v["origin"],"observed_at":v["observed_at"],
                 "recorded_at":"2026-12-13T09:01:00+08:00","payload":raw,"payload_sha256":p.digest(raw)}
            self.assertEqual(p.validate_record(row),v)
            changed=dict(row,payload=raw+" ")
            with self.assertRaises(ValueError):p.validate_record(changed)
            with self.assertRaises(ValueError):p.validate_record(dict(row,recorded_at="2026-12-14T09:00:00+08:00"))
            self.assertIsNone(p.capture_payload(parent,detail,now=stamp("2026-12-14 09:00"),commit="a"*40))

    def test_simulation_lead_excludes_first_week_wealth(self):
        d={"w":np.array([.5,.4]),"cash":.1,"mu":np.log(np.array([1.02,1.02])),
           "initial":np.array([.0001,.0001]),"omega":np.array([.00001,.00001]),
           "alpha":np.array([0.,0.]),"beta":np.array([.9,.9]),"target":np.eye(2),
           "next":np.eye(2),"diag":{"a":0.,"b":.9}}
        class ZeroRng:
            def normal(self,size):return np.zeros(size)
        with patch.object(dcc.np.random,"default_rng",return_value=ZeroRng()):
            a=dcc.simulate(d,"CCC_NORMAL",1,1000,42)
            b=dcc.simulate(d,"CCC_NORMAL",1,1000,42,lead_weeks=1)
        self.assertAlmostEqual(a["tail"]["0.95"]["var_loss"],-.018)
        self.assertEqual(a,b)


if __name__=="__main__":
    unittest.main()

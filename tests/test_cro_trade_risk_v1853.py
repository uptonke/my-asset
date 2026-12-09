import sys
import unittest
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from cro_trade_risk_v1853 import archived_panel, compare, paired_mc, ARCHIVE_COLUMNS, weight_vector

def fixture(n=104):
    end=date(2026,12,5)
    days=[str(end-timedelta(weeks=n-i)) for i in range(n+1)]
    assets=[];rows=[]
    for j,t in enumerate(("A","B","SPY")):
        a={"asset_id":"asset:"+t,"ticker":t,"currency":"TWD" if t!="SPY" else "USD","kind":"asset","identity_status":"VERIFIED_PROVIDER_ID","provider_symbol":t}
        assets.append(a);price=100.0;fx=32.0 if t=="SPY" else 1.0
        for i,d in enumerate(days):
            change=.004+.025*np.sin((i+j*4)*(.23+j*.11))
            if i:price*=1+change
            r={k:None for k in ARCHIVE_COLUMNS}
            r.update(asset_id=a["asset_id"],timestamp=d,raw_price=price,adjusted_price=price,fx_rate=fx,price_date=str(date.fromisoformat(d)-timedelta(days=1)),fx_date=str(date.fromisoformat(d)-timedelta(days=1)) if t=="SPY" else None,twd_total_return_proxy=float(change) if i else None,quality="RETROSPECTIVE_ADJUSTED_PROXY")
            rows.append([r[k] for k in ARCHIVE_COLUMNS])
    p={"version":"1.0.3","frequency":"W-SAT","research_only":True,"execution_permission":False,"historical_universe_certified":False,"observed_at":"2026-12-06T00:00:00+00:00","timestamps":days,"columns":ARCHIVE_COLUMNS,"assets":assets,"rows":rows}
    return record(p),p,[{"id":t,"currency":"TWD","provider_symbol":t} for t in ("A","B")]

def record(p):
    raw=json.dumps(p,allow_nan=False)
    return {"vintage_week":"2026-11-30","observed_at":p["observed_at"],"recorded_at":"2026-12-06T01:00:00+00:00","payload":raw,"payload_sha256":hashlib.sha256(raw.encode()).hexdigest()}

PROXY={"pre":{"weights_pct":{"A":40,"B":40},"cash_pct":20},"post":{"weights_pct":{"A":60,"B":20},"cash_pct":20}}
CUTOFF="2026-12-07T00:00:00+08:00"

class TestRisk(unittest.TestCase):
    def test_archive_and_common_random_numbers(self):
        r,p,h=fixture()
        frame,beta,receipt=archived_panel(r,CUTOFF,"2026-12-05",h)
        self.assertEqual(len(frame),104)
        result=compare(frame,beta,PROXY,receipt)
        self.assertEqual(result["status"],"ARCHIVED_FIXED_WEIGHT_RESEARCH_ONLY")
        self.assertIsNotNone(result["pre"]["beta_spy_twd"])
        self.assertAlmostEqual(sum(x["vol_pp"] for x in result["component_delta"].values()),result["delta"]["annual_vol_pct"])
        self.assertAlmostEqual(sum(x["es95_pp"] for x in result["component_delta"].values()),result["delta"]["historical_weekly_es95_loss_pct"])
        self.assertEqual(result["mc"]["status"],"RESEARCH_ONLY")
        w=weight_vector(frame,PROXY["pre"])
        same=paired_mc(frame,w,w)
        self.assertEqual(same["delta"],{"var95_loss_pct":0.0,"es95_loss_pct":0.0})
    def test_no_lookahead_or_tamper(self):
        r,p,h=fixture()
        with self.assertRaises(ValueError): archived_panel(r,"2026-12-06T00:00:00+08:00","2026-12-05",h)
        with self.assertRaises(ValueError): archived_panel({**r,"payload_sha256":"0"*64},CUTOFF,"2026-12-05",h)
    def test_missing_latest_row_no_gap_stitch(self):
        r,p,h=fixture()
        p["rows"]=[row for row in p["rows"] if not (row[0]=="asset:A" and row[1]=="2026-12-05")]
        with self.assertRaises(ValueError): archived_panel(record(p),CUTOFF,"2026-12-05",h)
    def test_short_sample_no_tail_or_mc(self):
        r,p,h=fixture(30)
        frame,beta,receipt=archived_panel(r,CUTOFF,"2026-12-05",h)
        result=compare(frame,beta,PROXY,receipt)
        self.assertIsNone(result["pre"]["historical_weekly_es95_loss_pct"])
        self.assertEqual(result["mc"]["status"],"UNAVAILABLE")
    def test_zero_after_sell(self):
        r,p,h=fixture()
        frame,beta,receipt=archived_panel(r,CUTOFF,"2026-12-05",h)
        out=compare(frame,beta,{**PROXY,"post":{"weights_pct":{"A":0,"B":40},"cash_pct":60}},receipt)
        self.assertEqual(out["mc"]["status"],"RESEARCH_ONLY")
        self.assertEqual(out["post"]["components"]["A"]["vol_pp"],0)
if __name__=="__main__": unittest.main()

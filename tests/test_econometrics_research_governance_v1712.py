import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_calendar_alignment_v1712 import (parse_rates,rate_at,mark,gap_audit,build_alignment,replay,
    revalidate,contiguous,VERSION,RATE_NAME,NAMES,COSTS,digest)
from test_econometrics_research_governance_v179 import fixture

class CalendarTests(unittest.TestCase):
    def test_rate_schema_and_timing(self):
        meta,r=parse_rates(("日,"+RATE_NAME+"\n2026/02/11,0.8\n115/02/23,0.9\n").encode())
        self.assertEqual(meta["observations"],2)
        self.assertEqual(rate_at(r,"2026-02-23")["rate_date"],"2026-02-11")
        self.assertAlmostEqual(rate_at(r,"2026-02-23")["weekly_proxy_return"],.008*7/365)
        self.assertIsNone(rate_at(r,"2026-03-20"))
        with self.assertRaises(ValueError):parse_rates(("日,"+RATE_NAME+"\n2026/02/11,.8\n2026/02/11,.9").encode())
        with self.assertRaises(ValueError):parse_rates(b"Date,Rate\n2026-02-11,0.8")
    def test_closed_vs_missing(self):
        resolver=lambda a,d:"2026-02-11" if a=="0050" else d
        v,m=mark({"2026-02-11":100.},"0050","2026-02-20",resolver)
        self.assertEqual(v,100.);self.assertEqual(m["status"],"CALENDAR_CARRY")
        v,m=mark({"2026-02-11":100.},"VOO","2026-02-20",resolver)
        self.assertIsNone(v);self.assertEqual(m["status"],"MISSING_EXPECTED_MARK")
        self.assertIsNone(mark({"2026-02-11":30.},"FX_USDTWD","2026-02-20",resolver)[0])
    def test_replay_fee_and_pretrade_boundary(self):
        common={"2026-01-02":{"A":100.},"2026-01-09":{"A":110.},"2026-01-16":{"A":121.}}
        def fold(e,d,fee):
            return {"execution_date":e,"train_end":(date.fromisoformat(e)-timedelta(days=1)).isoformat(),
                    "test_start":d,"test_end":d,"methods":{k:{"target_weights":{"A":1.},"oneoff_cost_pct":fee} for k in NAMES}}
        s={"folds":[fold("2026-01-02","2026-01-09",1.),fold("2026-01-09","2026-01-16",2.)],
           "period_matrix":{"candidate_names":list(NAMES),"dates":["2026-01-09","2026-01-16"],
                            "net_returns":[[.99*1.1-1]*5,[.98*1.1-1]*5]},
           "aggregate":{k:{"ending_nav_index":100*.99*1.1*.98*1.1} for k in NAMES}}
        marks={**common,"2026-01-07":{"A":105.}}
        marks=dict(sorted(marks.items()))
        rows=replay(s,common,marks,["A"])
        np.testing.assert_allclose([v[0] for v in rows],[1.,.99*1.05,.99*1.1,.99*1.1*.98*1.1])
        s["period_matrix"]["net_returns"][0][0]=.2
        with self.assertRaisesRegex(ValueError,"LEGACY_PERIOD_RECONCILIATION"):replay(s,common,marks,["A"])
    def test_end_to_end_replay(self):
        ds=["2026-01-02","2026-01-09","2026-01-16"]
        prices={d:{"0050":v} for d,v in zip(ds,[100.,110.,121.])}
        raw={"0050":{d:p["0050"] for d,p in prices.items()},"FX_USDTWD":{d:30. for d in ds}}
        s={"start":ds[0],"end":ds[-1],"folds":[{"execution_date":ds[0],"train_end":"2026-01-01",
           "test_start":ds[1],"test_end":ds[-1],"methods":{k:{"target_weights":{"0050":1.},"oneoff_cost_pct":0.} for k in NAMES}}],
           "period_matrix":{"candidate_names":list(NAMES),"dates":ds[1:],"net_returns":[[.1]*5,[.1]*5]},
           "aggregate":{k:{"ending_nav_index":121.} for k in NAMES}}
        src={"config":{"universe":[{"ticker":"0050","currency":"TWD"}]},
             "period_input_sha256":digest({"dates":ds,"columns":["0050"],"prices":[[100.],[110.],[121.]]}),
             "scenarios":[{**s,"cost_multiplier":c} for c in COSTS]}
        a=build_alignment(src,raw,prices,{"status":"AVAILABLE"},{"2026-01-01":1.},resolver=lambda a,d:d)
        self.assertEqual(a["status"],"RESEARCH_ONLY")
        np.testing.assert_allclose(a["scenarios"][0]["weekly_rows"][0]["net_returns"],[.1]*5)
        raw["0050"]["2026-01-09"]=109.
        self.assertEqual(build_alignment(src,raw,prices,{}, {},resolver=lambda a,d:d)["status"],"BLOCKED")
    def test_revalidation_guards(self):
        source=fixture()
        self.assertEqual(revalidate(source,None)["reason"],"REGENERATE_OPTIMIZER_WITH_ALIGNMENT")
        rows=[]
        for i in range(5):
            d=date(2026,1,9)+timedelta(weeks=i);p=d-timedelta(days=7)
            rate={"rate_date":(p-timedelta(days=1)).isoformat(),"age_days":1,"annual_percent":1.,"weekly_proxy_return":.01*7/365}
            rows.append({"friday":d.isoformat(),"start_friday":p.isoformat(),"rate":rate,
                         "net_returns":[.01]*5,"excess_return_proxy":[.01-rate["weekly_proxy_return"]]*5})
        aligned={"status":"RESEARCH_ONLY","version":VERSION,"source_input_sha256":source["source_input_sha256"],
                 "inference_permission":False,"rate":{},"scenarios":[{"cost_multiplier":c,"candidate_names":list(NAMES),
                  "legacy_period_reconciliation":"PASS","weekly_rows":[dict(r) for r in rows]} for c in COSTS]}
        r=revalidate(source,aligned)
        self.assertEqual(r["status"],"READINESS_DIAGNOSTIC")
        self.assertIsNone(r["formal_dsr"]);self.assertIsNone(r["formal_pbo"])
        self.assertEqual(r["scenarios"][0]["longest_excess_weeks"],5)
        aligned["scenarios"][0]["weekly_rows"][0]["excess_return_proxy"]=[.03]*5
        self.assertEqual(revalidate(source,aligned)["status"],"BLOCKED")
    def test_full_conditional_revalidation(self):
        source=fixture(110)
        start=date(2023,1,6)
        a=np.random.default_rng(812).normal(.001,.018,(104,5))
        rows=[]
        for i,ret in enumerate(a):
            p=start+timedelta(weeks=i);d=p+timedelta(days=7)
            rate={"rate_date":(p-timedelta(days=1)).isoformat(),"age_days":1,
                  "annual_percent":1.,"weekly_proxy_return":.01*7/365}
            rows.append({"friday":d.isoformat(),"start_friday":p.isoformat(),"rate":rate,
                         "net_returns":ret.tolist(),"excess_return_proxy":(ret-rate["weekly_proxy_return"]).tolist()})
        aligned={"status":"RESEARCH_ONLY","version":VERSION,"source_input_sha256":source["source_input_sha256"],
                 "inference_permission":False,"rate":{},"scenarios":[{"cost_multiplier":c,"candidate_names":list(NAMES),
                  "legacy_period_reconciliation":"PASS","weekly_rows":[dict(r) for r in rows]} for c in COSTS]}
        r=revalidate(source,aligned)
        self.assertEqual(r["status"],"READINESS_DIAGNOSTIC")
        self.assertIsNone(r["formal_dsr"]);self.assertIsNone(r["formal_pbo"])
        for q in r["scenarios"]:
            self.assertEqual(q["longest_excess_weeks"],104)
            self.assertEqual(len(q["conditional_dsr_grid"]),5)
            self.assertEqual([p["planned_splits"] for p in q["partition_summaries"]],[20,70,252,924])
            self.assertIsNotNone(q["conditional_pbo"])
            self.assertTrue(all("splits" not in p for p in q["partition_summaries"]))
        aligned["scenarios"][1]["weekly_rows"][0].update(net_returns=None,excess_return_proxy=None)
        self.assertEqual(revalidate(source,aligned)["status"],"BLOCKED")

if __name__=="__main__":unittest.main()

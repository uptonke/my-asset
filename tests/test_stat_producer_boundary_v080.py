"""Canonical producer/report boundary fixtures. No market fetch or production writes."""
from datetime import date, timedelta
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_matched_research import matched_report, METHODS
from monte_carlo_research import simulate
import mc_optimizer_penalty_robustness_v210 as robustness
from econometrics_trial_registry_v1713 import audit_forward, START, plus, boundary
from test_econometrics_research_governance_v1713 import fixture as econ_fixture
from scripts.stat_financial_adapters_v060 import adapt, digest

def run(module,payload,asof,**binding):
    d=date.fromisoformat(asof)
    available=(d+timedelta(days=1)).isoformat()+"T00:00:00Z"
    c=dict(module=module,as_of=asof,available_at=available,payload=payload)
    before=copy.deepcopy(c)
    out=adapt(c,expected_sha256=digest(c),decision_at=available,max_age_days=3,**binding)
    assert c==before, "producer receipt mutated"
    return out

class ProducerBoundaryTests(unittest.TestCase):
    def test_perf_matched_report_real_function(self):
        def branch(values):
            dates=[(date(2026,1,3)+timedelta(weeks=i)).isoformat() for i in range(len(values))]
            return dict(status="RESEARCH_ONLY",start=dates[0],end=dates[-1],
                        evaluation_weeks=len(values)-1,planned_weeks=len(values)-1,
                        initial_weights={"synthetic":1.0},
                        nav_path=[dict(date=d,**{m:v for m in METHODS}) for d,v in zip(dates,values)])
        a,b=branch([100,110,99]),branch([100,100,100])
        report=matched_report({"a":a,"b":b})
        out=run("PERF",report,"2026-01-24",expected_family=["a","b"])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["comparison"],report["comparison"])
        self.assertAlmostEqual(out["context"]["comparison"]["a"]["buy_hold"]["net_return_pct"],-1,places=10)
        self.assertAlmostEqual(out["context"]["comparison"]["a"]["buy_hold"]["max_drawdown_pct"],-10,places=10)
        partial=matched_report({"a":branch([100,110,99,120]),"b":b})
        out=run("PERF",partial,"2026-01-24",expected_family=["a","b"])
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["context"]["coverage"]["a"]["excluded_after_common"],1)
        self.assertEqual(out["context"]["comparison"],report["comparison"])

    def test_mc_real_simulation_and_partial_model(self):
        ds=[(date(2024,1,6)+timedelta(weeks=i)).isoformat() for i in range(104)]
        rng=np.random.default_rng(810)
        r=rng.normal(.001,.02,(104,2))
        report=simulate(ds,r,[.4,.4],ds[-1],models=("NORMAL_SAMPLE","NORMAL_SHRINK"),horizon=4,n_sims=1000,seed=810)
        out=run("MC",report,ds[-1],expected_family=["NORMAL_SAMPLE","NORMAL_SHRINK"])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["models"],report["models"])
        self.assertAlmostEqual(out["context"]["models"]["NORMAL_SAMPLE"]["tail"]["0.99"]["expected_tail_count"],10)
        partial=simulate(ds,r,[.4,.4],ds[-1],models=("NORMAL_SAMPLE","JUMP_STRESS"),horizon=4,n_sims=1000,seed=810)
        self.assertEqual(partial["models"]["JUMP_STRESS"]["status"],"UNAVAILABLE")
        out=run("MC",partial,ds[-1],expected_family=["NORMAL_SAMPLE","JUMP_STRESS"])
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["context"]["models"]["JUMP_STRESS"],{"status":"UNAVAILABLE"})

    def test_econ_canonical_forward_audit_pending_complete_and_missing(self):
        freeze,implementation,reg,losses=econ_fixture()
        def result(now,records):
            forward=audit_forward(reg,now,freeze,records,losses,implementation)
            p=dict(version="ECON_1.7.13.1-1.7.13.7",status="READINESS_DIAGNOSTIC",
                   inference_permission=False,formal_confirmation=False,forward=forward)
            return run("ECON",p,now[:10],expected_protocol_sha256=reg["protocol_sha256"]),forward
        pending,_=result("2026-12-13T13:00:00Z",[])
        self.assertEqual(pending["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(pending["context"]["horizons"][0]["counts"],{"PENDING":48})
        records=[dict(origin=plus(START,k),recorded_at=boundary(plus(START,k)).isoformat(),
                      payload_sha256="a"*64) for k in range(60)]
        for h in losses["horizons"]:
            h["origins"]=[dict(origin=plus(START,k),target=plus(START,k+h["horizon"]),
                               asset_count=10,losses=[.01]*5) for k in range(48)]
        complete,f=result("2028-03-01T00:00:00Z",records)
        self.assertEqual(complete["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(complete["context"]["horizons"][2]["counts"],f["horizons"][2]["counts"])
        self.assertFalse(complete["inference_permission"])
        missing,_=result("2028-03-01T00:00:00Z",records[:20]+records[21:])
        self.assertEqual(missing["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(missing["context"]["admission"],"BLOCKED_MISSING_MATURE_EVIDENCE")

    def test_opt_canonical_matched_summary_with_injected_replay_boundary(self):
        # Isolate report composition and real wf.summarize from solver variation.
        # This is not a test of solver or adaptive penalty selection.
        ds=[(date(2026,1,3)+timedelta(weeks=i)).isoformat() for i in range(26)]
        rows=[dict(date=d,net_return=0.,gross_return=0.,rebalance=False,
                   turnover=0.,cost_initial_nav=0.,cap_adjusted=False,end_weights=[.5,.5]) for d in ds]
        family=[(name,copy.deepcopy(rows),copy.deepcopy(rows),[],None,None) for name in robustness.NAMES]
        with patch.object(robustness,"replay",side_effect=lambda *a:(copy.deepcopy(rows),None)):
            p=robustness.matched(ds,None,None,26,0,family)
            out=run("OPT",p,ds[-1])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["rows"],p["rows"])
        self.assertEqual(len(p["rows"]),10)
        self.assertEqual(p["rows"][0]["metrics"]["net_cumulative"],0)
        self.assertIsNone(p["rows"][0]["metrics"]["sharpe_zero_cash"])
        with patch.object(robustness,"replay",side_effect=lambda *a:(copy.deepcopy(rows[:25]),{"reason":"synthetic"})):
            partial=robustness.matched(ds,None,None,26,0,family)
            out=run("OPT",partial,ds[-1])
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["context"]["common_weeks"],25)

if __name__=="__main__":
    unittest.main()

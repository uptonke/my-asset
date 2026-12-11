import sys,unittest
from pathlib import Path
from datetime import date,timedelta
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_turnover_v210 as t
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt

class TurnoverTests(unittest.TestCase):
    def fixture(self,n=60):
        rng=np.random.default_rng(210)
        r=rng.normal(size=(n,4))*np.array([.05,.025,.012,.009])
        return [str(date(2024,1,6)+timedelta(weeks=i)) for i in range(n)],r,np.array([.20,.18,.15,.12])
    def test_penalty_reduces_single_origin_turnover_and_preserves_constraints(self):
        _,r,w=self.fixture()
        for name in t.NAMES:
            turns=[]
            for p in t.PENALTIES:
                target=t.solve_penalized(r[:26],w,name,p)
                self.assertAlmostEqual(target.sum(),1.,places=10)
                self.assertAlmostEqual(target[-1],1-w.sum(),places=8)
                self.assertTrue(np.all(target[:-1]<=np.maximum(.2,w)+opt.TOL))
                turns.append(np.abs(target[:-1]-w).sum()/2)
            self.assertTrue(all(a>=b-1e-6 for a,b in zip(turns,turns[1:])))
            self.assertLessEqual(turns[0],opt.CAP+opt.TOL)
    def test_replay_no_future_leakage_and_fee(self):
        ds,r,w=self.fixture(31)
        a,f=t.replay(ds,r,w,26,26,t.NAMES[0],.05)
        self.assertIsNone(f)
        q=r.copy();q[-1]=[.1,-.1,.2,-.2]
        b,g=t.replay(ds,q,w,26,26,t.NAMES[0],.05)
        self.assertIsNone(g)
        self.assertEqual(a[:-1],b[:-1])
        self.assertEqual(a[-1]["target_weights"],b[-1]["target_weights"])
        for x in a:
            self.assertLess(x["training_end"],x["date"])
            self.assertLessEqual(x["turnover"],opt.CAP+1e-10)
    def test_history_diagnostic_never_imputes(self):
        a={"selected":"CANONICAL","extended_status":"OVERLAP_CONFLICT_OR_UNVERIFIED","canonical":{"grid_weeks":104,"common_contiguous_weeks":69,"limiting_assets":["A"],"assets":[{"asset_id":"A","classification":"INTERNAL_GAP"}]},"overlap":{"changed_pairs":1}}
        d=t.history_diagnostic(a)
        self.assertEqual(d["lanes"][0]["weeks_to_104_plus_26_test"],61)
        self.assertEqual(d["overlap"]["changed_pairs"],1)
        self.assertEqual(d["selected"],"CANONICAL")

    def test_direct_qp_and_explicit_failed_solver_diagnostic(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        _,r,w=self.fixture()
        diag={}
        t.solve_penalized(r[:26],w,t.NAMES[0],.05,diagnostics=diag)
        self.assertEqual(diag["method"],"DIRECT_QP")
        bad=SimpleNamespace(x=np.full(2*len(w)+1,np.nan),status=9,success=False)
        diag={}
        with patch.object(t,"minimize",return_value=bad):
            with self.assertRaisesRegex(ValueError,"PENALIZED_SOLVE_FAILED"):
                t.solve_penalized(r[:26],w,t.NAMES[0],.05,diagnostics=diag)
        self.assertEqual([x["method"] for x in diag["attempts"]],["DIRECT_QP","EPIGRAPH"])
        self.assertTrue(all(x["reason"]=="NONFINITE_SOLUTION" for x in diag["attempts"]))

    def test_precision_evidence_is_not_eligibility(self):
        from monte_carlo_history import precision_evidence,conflict_components
        def record(raw,adj,day,ret=None):
            return {"raw_price":raw,"adjusted_price":adj,"fx_rate":1.,"price_date":day,
                    "quality":"RETROSPECTIVE_ADJUSTED_PROXY","twd_total_return_proxy":ret}
        a=100.;b=110.;v=float(np.nextafter(np.float32(b),np.float32(np.inf)))
        old={"2025-07-26":record(a,a,"2025-07-25"),"2025-08-02":record(b,b,"2025-08-01",b/a-1)}
        new={"2025-07-26":record(a,a,"2025-07-25"),"2025-08-02":record(b,v,"2025-08-01",v/a-1)}
        e=precision_evidence(old,new,"2025-08-02",conflict_components(old,new,"2025-08-02"))
        self.assertEqual(e["status"],"FLOAT32_SCALE_COMPATIBLE_NOT_PROVEN")
        self.assertTrue(e["eligibility_unchanged"])
        new["2025-08-02"]["raw_price"]=111.
        self.assertEqual(precision_evidence(old,new,"2025-08-02",conflict_components(old,new,"2025-08-02"))["status"],"RAW_PRICE_ENDPOINT_DIFFERENCE")

    def test_paired_identical_baseline_and_dates(self):
        from mc_optimizer_penalty_validation_v210 import paired
        dates,r,w=self.fixture(69)
        runs=[]
        for name in t.NAMES:
            for p in t.PENALTIES:
                rows=[{"date":d,"net_return":.001} for d in dates[26:]]
                runs.append((name,p,rows,None))
        a=paired(runs,43)
        self.assertEqual(len(a["comparisons"]),6)
        for c in a["comparisons"]:
            self.assertEqual(len(c["intervals"]),2)
            for b in c["intervals"]:
                self.assertEqual(b["lower"],0.)
                self.assertEqual(b["upper"],0.)
        self.assertEqual(paired(runs,25)["status"],"INSUFFICIENT_SAMPLE")
        runs[1][2][0]["date"]="2099-01-01"
        with self.assertRaisesRegex(ValueError,"PAIRED_DATE_MISMATCH"):paired(runs,43)

    def test_nested_origin_future_invariance_and_same_baseline(self):
        from mc_optimizer_penalty_validation_v210 import select_penalty,outer_replay,nested,INNER
        dates,r,w=self.fixture(69)
        origin=26+INNER
        a,receipt=select_penalty(dates,r,w,26,origin,t.NAMES[0])
        q=r.copy();q[origin:]*=-2
        b,receipt2=select_penalty(dates,q,w,26,origin,t.NAMES[0])
        self.assertEqual((a,receipt),(b,receipt2))
        self.assertLess(receipt["inner_end"],dates[origin])
        x,sel,f=outer_replay(dates,r,w,26,origin,t.NAMES[0])
        y,sel2,g=outer_replay(dates,q,w,26,origin,t.NAMES[0])
        self.assertIsNone(f)
        self.assertIsNone(g)
        self.assertEqual(sel[0],sel2[0])
        self.assertEqual(x[0]["target_weights"],y[0]["target_weights"])
        # Real solver integration may block at a numerical failure. Keep the
        # observed common prefix and require a diagnostic, not a forced pass.
        actual=nested(dates,r,w,26)
        if actual["status"]=="PARTIAL_RESEARCH":
            failures=[f for lane in actual["rows"] for f in (lane["failure"],lane["baseline_failure"]) if f]
            self.assertTrue(failures)
            for f in failures:
                self.assertIn("stage",f)
                self.assertIn("date",f)
                if f["stage"]=="INNER_SELECTION":
                    self.assertIn("inner_candidate",f)
            self.assertLess(actual["common_weeks"],27)
        else:
            self.assertEqual(actual["status"],"DESCRIPTIVE_ONLY")
            self.assertEqual(actual["common_weeks"],27)
        # Controlled feasible target isolates the chronology from the optimizer.
        from unittest.mock import patch
        def hold(train,pre,name,penalty,**kw):
            return wf.full_weights(pre)
        with patch.object(t,"solve_penalized",side_effect=hold),patch("mc_optimizer_penalty_validation_v210.solve_penalized",side_effect=hold):
            z=nested(dates,r,w,26)
        self.assertEqual(z["common_weeks"],27)
        self.assertEqual(z["status"],"DESCRIPTIVE_ONLY")
        for lane in z["rows"]:
            self.assertEqual(lane["intervals"][0]["weeks"],27)
            self.assertTrue(all(a["inner_end"]<a["outer_date"] for a in lane["selections"]))
        self.assertEqual(nested(dates[:67],r[:67],w,26)["status"],"INSUFFICIENT_SAMPLE")

    def test_nested_failed_inner_candidate_never_selects_remaining_lambdas(self):
        from unittest.mock import patch
        from mc_optimizer_penalty_validation_v210 import nested
        dates,r,w=self.fixture(69)
        with patch("mc_optimizer_penalty_validation_v210.replay",return_value=([],{"date":dates[26],"stage":"SOLVE","reason":"PENALIZED_SOLVE_FAILED"})):
            z=nested(dates,r,w,26)
        self.assertEqual(z["status"],"PARTIAL_RESEARCH")
        self.assertEqual(z["common_weeks"],0)
        for lane in z["rows"]:
            self.assertEqual(lane["failure"]["inner_candidate"]["penalty"],0.)
            self.assertEqual(lane["selections"],[])
            self.assertIsNone(lane["adaptive"])

if __name__=="__main__":unittest.main()

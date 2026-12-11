import sys,unittest,copy,hashlib,json
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import mc_optimizer_cro_candidates_v211 as c
import monte_carlo_research as mc
import mc_optimizer_walkforward as wf
from mc_optimizer_governance import source_binding,digest
from agent_research_telemetry_v1861 import sanitize_policy_mc_candidates

class CandidateEvidenceTests(unittest.TestCase):
    def fixture(self):
        ds=[str(date(2025,1,4)+timedelta(weeks=i)) for i in range(52)]
        r=np.random.default_rng(211).normal(size=(52,4))*np.array([.04,.03,.02,.01])
        w=np.array([.2,.18,.15,.12])
        holdings=[{"ticker":str(i),"bucket":"global_equity"} for i in range(4)]
        assets=[{"asset_id":str(i)} for i in range(4)]
        ids=[a["asset_id"] for a in assets]
        parent={"nav_as_of":ds[-1]};panel={"observed_at":"2026-01-01T00:00:00Z"}
        o={"training_weeks":52,"as_of":ds[-1],"observed_at":panel["observed_at"],"assets":ids,
            "exposure_basis":"VALID_AUTOMATED_CAPTURE","history_source":"CANONICAL",
            "research_only":True,"execution_permission":False,"optimizer_permission":False,"trade_signal_enabled":False,
            "input_sha256":hashlib.sha256(json.dumps({"dates":ds,"assets":ids,"returns":r.tolist(),"weights":w.tolist()},sort_keys=True,allow_nan=False).encode()).hexdigest()}
        ex={"basis":"VALID_AUTOMATED_CAPTURE"}
        o["source_binding"]=source_binding(parent,panel,o,ds,r,w,ids)
        parent["mc_optimizer_research"]=o
        return parent,panel,o,(ds,r,w,holdings,assets,ex)

    def test_same_shocks_match_existing_current_and_charge_fee_once(self):
        _,_,_,(ds,r,w,_,_,_)=self.fixture()
        pre=wf.full_weights(w);zero=pre.copy();zero[-1]+=zero[0];zero[0]=0.
        jump=[[.1,-.1,.03] for _ in w]
        out=c.shared_paths(ds,r,w,[pre,pre,zero],[0.,.001,0.],jump,n_sims=1000)
        expected=mc.simulate(ds,r,w,ds[-1],models=c.MODELS,minimum=52,n_sims=1000,jump_specs=jump)
        for model in c.MODELS:
            a=out[0][model];b=expected["models"][model]
            self.assertAlmostEqual(a["var95_loss"],b["tail"]["0.95"]["var_loss"],places=10)
            self.assertAlmostEqual(a["es95_loss"],b["tail"]["0.95"]["es_loss"],places=10)
            self.assertAlmostEqual(a["median_return"],b["terminal_return_quantiles"]["0.5"],places=10)
            self.assertAlmostEqual(out[1][model]["var95_loss"],1-.999*(1-a["var95_loss"]),places=10)
            self.assertAlmostEqual(out[1][model]["es95_loss"],1-.999*(1-a["es95_loss"]),places=10)
            self.assertTrue(np.isfinite(out[2][model]["var95_loss"]))

    def test_full_candidate_matrix_receipt_and_forgery(self):
        parent,panel,o,inputs=self.fixture()
        # Exercise the real solver and shared scenario engine; shrink simulation size in the test only.
        original=c.shared_paths
        with patch.object(c,"shared_paths",side_effect=lambda *args,**kwargs:original(*args,n_sims=1000,**kwargs)):
            report=c.build(parent,panel,o,*inputs)
            self.assertEqual(len(report["rows"]),9)
            witness=report["browser_witness_v216"]
            self.assertEqual(hashlib.sha256(witness["payload"].encode()).hexdigest(),witness["sha256"])
            payload=json.loads(witness["payload"])
            self.assertEqual(len(payload["models"]),3)
            self.assertTrue(all(len(v["gross"])==13 and len(v["terminal"])==8 for v in payload["models"].values()))
            import shutil,subprocess
            if shutil.which("node"):
                runner=Path(__file__).resolve().parents[1]/"scripts"/"mc_opt_browser_audit_v216.mjs"
                o[c.KEY]=report
                o["source_binding"]=report["source"]
                # Synthetic path count is intentionally 1000, report production count remains 20k.
                test_parent=copy.deepcopy(parent)
                test_parent["mc_optimizer_research"][c.KEY]["simulation_count"]=1000
                result=subprocess.run(["node",str(runner),"--test-1000"],input=json.dumps(test_parent),text=True,capture_output=True)
                self.assertEqual(result.returncode,0,result.stdout)
                test_parent["mc_optimizer_research"][c.KEY]["browser_witness_v216"]["payload"]+=" "
                result=subprocess.run(["node",str(runner),"--test-1000"],input=json.dumps(test_parent),text=True,capture_output=True)
                self.assertNotEqual(result.returncode,0)

            self.assertFalse(report["execution_permission"])
            self.assertEqual(report["promotion"],"BLOCKED")
            self.assertEqual(report["comparison_v212"]["status"],"DESCRIPTIVE_ONLY")
            self.assertEqual(len(report["comparison_v212"]["rows"]),9)
            self.assertEqual(report["comparison_v212"]["promotion"],"BLOCKED")
            d=report["diagnostics_v214b"]
            self.assertEqual(d["promotion"],"BLOCKED")
            self.assertEqual(len(d["pairs"]),36)
            self.assertEqual(len(d["rows"]),9)
            self.assertEqual(d["near_pair_count"],sum(p["near"] for p in d["pairs"]))
            for row in d["rows"][1:]:
                self.assertAlmostEqual(row["objective"],row["normalized_variance"]+row["penalty_component"],places=12)
                self.assertLessEqual(row["raw_target_turnover"],.10+1e-7)

            for row in report["rows"]:
                self.assertAlmostEqual(sum(row["weights"]),1.,places=10)
                self.assertLessEqual(row["turnover_oneway"],.10+1e-9)
                self.assertAlmostEqual(row["fee_fraction"],.005*row["turnover_oneway"],places=10)
                self.assertTrue(all(m["es95_loss"]>=m["var95_loss"]-1e-12 for m in row["risk"].values()))
            o[c.KEY]=report
            receipt=c.verify(parent,{},parent["nav_as_of"],selected=(panel,inputs))
            self.assertEqual(len(receipt["comparison"]),9)
            self.assertNotIn("weights",receipt["comparison"][0])
            safe=sanitize_policy_mc_candidates({c.CRO_KEY:receipt})[c.CRO_KEY]
            self.assertNotIn("comparison",safe)
            self.assertEqual(safe["result_sha256"],report["result_sha256"])
            forged=copy.deepcopy(report);forged["rows"][0]["risk"]["NORMAL_SHRINK"]["var95_loss"]+=.001
            o[c.KEY]=forged
            with self.assertRaisesRegex(ValueError,"CANDIDATE_HASH_MISMATCH"):c.verify(parent,{},parent["nav_as_of"],selected=(panel,inputs))
            forged["result_sha256"]=digest({k:v for k,v in forged.items() if k!="result_sha256"})
            with self.assertRaisesRegex(ValueError,"CANDIDATE_REPLAY_MISMATCH"):c.verify(parent,{},parent["nav_as_of"],selected=(panel,inputs))
            o[c.KEY]=report
            with self.assertRaisesRegex(ValueError,"CANDIDATE_SOURCE_UNAVAILABLE"):c.verify(parent,{},"2026-12-12",selected=(panel,inputs))

class CandidateComparisonTests(unittest.TestCase):
    def rows(self):
        from mc_optimizer_turnover_v210 import NAMES,PENALTIES
        ids=["CURRENT"]+[name+":"+str(p) for name in NAMES for p in PENALTIES]
        rows=[]
        for i,key in enumerate(ids):
            # Base and exact duplicates remain nondominated, a second point trades
            # turnover for lower tail loss, and a third is strictly dominated.
            median,es,turn,vol=(.03,.12,0.,.2) if i in (0,4,5,6,7,8) else (
                (.04,.09,.05,.18) if i==1 else ((.02,.13,.06,.23) if i==2 else (.04,.09,.05,.18)))
            risk={m:{"median_return":median,"var95_loss":es-.02,"es95_loss":es,
                     "loss_probability":.3,"p95_max_drawdown":.15} for m in c.MODELS}
            rows.append({"id":key,"annualized_volatility":vol,"turnover_oneway":turn,
                         "fee_fraction":.005*turn,"risk":risk})
        return rows

    def test_frontiers_deltas_and_ties(self):
        from mc_optimizer_candidate_comparison_v212 import build,frontier
        rows=self.rows();out=build(rows)
        self.assertEqual(out["promotion"],"BLOCKED")
        self.assertFalse(out["execution_permission"])
        self.assertEqual(len(out["rows"]),9)
        self.assertNotIn(rows[2]["id"],out["frontiers"]["ALL_MODELS"])
        self.assertIn(rows[0]["id"],out["frontiers"]["ALL_MODELS"])
        self.assertIn(rows[1]["id"],out["frontiers"]["ALL_MODELS"])
        self.assertIn(rows[3]["id"],out["frontiers"]["ALL_MODELS"])
        self.assertEqual(out["rows"][1]["es95_improved_model_count"],3)
        self.assertAlmostEqual(out["rows"][1]["models"][c.MODELS[0]]["delta_vs_current"]["median_return"],.01)
        self.assertAlmostEqual(out["rows"][1]["models"][c.MODELS[0]]["delta_vs_current"]["es95_loss"],-.03)
        self.assertEqual(frontier({"A":[1,2],"B":[1,2],"C":[1,3]}),{"A":[],"B":[],"C":["A","B"]})

    def test_model_disagreement_and_invalid_data(self):
        from mc_optimizer_candidate_comparison_v212 import build
        rows=self.rows()
        rows[1]["risk"][c.MODELS[-1]]["es95_loss"]=.2
        rows[1]["risk"][c.MODELS[-1]]["median_return"]=-.04
        out=build(rows)["rows"][1]
        self.assertEqual(out["es95_improved_model_count"],2)
        self.assertEqual(out["worst_es_models"],[c.MODELS[-1]])
        self.assertEqual(out["lowest_median_models"],[c.MODELS[-1]])
        self.assertAlmostEqual(out["worst_es95_loss"],.2)
        self.assertAlmostEqual(out["lowest_median_return"],-.04)
        rows[1]["risk"][c.MODELS[-1]]["median_return"]=float("nan")
        with self.assertRaises(ValueError):build(rows)
        with self.assertRaises(ValueError):build(rows[:-1])

class CandidateDiagnosticTests(unittest.TestCase):
    def test_exact_near_and_cap_distinct(self):
        from mc_optimizer_candidate_diagnostics_v214b import build
        from mc_optimizer_turnover_v210 import NAMES,PENALTIES
        ids=["CURRENT"]+[name+":"+str(p) for name in NAMES for p in PENALTIES]
        pre=np.array([.2,.2,.6])
        r=np.random.default_rng(17).normal(size=(52,2))*.02
        weights=[pre.copy() for _ in ids]
        weights[1]=np.array([.1,.3,.6])
        weights[2]=weights[1].copy()
        weights[3]=weights[1]+np.array([.0000005,-.0000005,0])
        raw={key:v.copy() for key,v in zip(ids,weights)}
        raw[ids[4]]=np.array([.1,.3,.6])
        rows=[]
        for i,key in enumerate(ids):
            rows.append({"id":key,"strategy":key.split(":")[0],
                "penalty":None if i==0 else float(key.split(":")[1]),
                "weights":weights[i].tolist(),"turnover_oneway":float(abs(weights[i]-pre).sum()/2),
                "cap_adjusted":i==4})
        out=build(rows,raw,r,pre)
        self.assertEqual(out["exact_unique_weight_count"],3)
        pairs={(p["a"],p["b"]):p for p in out["pairs"]}
        self.assertTrue(pairs[(ids[1],ids[2])]["exact"])
        self.assertTrue(pairs[(ids[1],ids[3])]["near"])
        self.assertFalse(pairs[(ids[1],ids[3])]["exact"])
        self.assertFalse(pairs[(ids[0],ids[1])]["near"])
        self.assertTrue(out["rows"][4]["raw_cap_near"])
        self.assertFalse(out["rows"][4]["executed_cap_near"])
        self.assertTrue(out["rows"][4]["execution_cap_adjusted"])
        self.assertAlmostEqual(out["rows"][4]["execution_target_distance"],.1)
        self.assertIsNone(out["rows"][0]["objective"])
        self.assertEqual(out["promotion"],"BLOCKED")
        raw[ids[1]]=np.array([float("nan"),.3,.6])
        with self.assertRaises(ValueError):build(rows,raw,r,pre)

if __name__=="__main__":unittest.main()

"""Hand-calculated synthetic references, adversarial scoring and actual local replay."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from aos.financial_benchmark import ARMS, FIXTURE_PATH, build_plan, evaluate
from aos.provider_contract import ContractError
from aos.provider_governance import fingerprint
from aos.workflow_runtime import WorkflowRuntime
from test_aos_safe_planning import fixture,args,NAV,PLAN_VERSION

RAW=FIXTURE_PATH.read_text(encoding="utf-8")
TASKS={t["id"]:t for t in json.loads(RAW)["tasks"]}
BUDGET={"max_tool_calls":4,"max_provider_tokens":1000,"max_worker_ms":40000,"max_usd_micros":100}


def plan(arms=ARMS,split="held_out_public",repeats=2):
    return build_plan(RAW,split=split,repeats=repeats,budget=BUDGET,arms=arms)


def observation(slot,cost=10):
    # Synthetic scoring witness ONLY, not measured model performance.
    r=TASKS[slot["task"]]["reference"]
    a={k:deepcopy(r[k]) for k in ("status","value","unit","evidence")}
    return {"slot_id":slot["id"],"input_sha256":slot["input_sha256"],"answer":a,"trace":[],
            "accounting":{"provider_tokens":10,"worker_ms":0,"latency_ms":5,
                "cost_basis":"SYNTHETIC_ESTIMATE","cost_usd_micros":cost,
                "cost_reference":"same-full-workflow-fixture","billing_uncertain":False}}


def score(p,obs):
    return evaluate(RAW,p,fingerprint(p),obs)


class FinancialBenchmarkTests(unittest.TestCase):
    def test_independent_answers_and_disjoint_families(self):
        self.assertAlmostEqual(TASKS["dietz"]["reference"]["value"],(122-100-20)/(100+0.5*20)*100)
        self.assertAlmostEqual(TASKS["attribution"]["reference"]["value"],-0.4+0.9-0.1)
        self.assertEqual(TASKS["tail_loss"]["reference"]["value"],(18+10)/2)
        self.assertEqual(TASKS["basis_points"]["reference"]["value"],125)
        a,b=plan(split="development"),plan()
        self.assertFalse({s["family"] for s in a["slots"]}&{s["family"] for s in b["slots"]})
        self.assertEqual(len(b["slots"]),6*7*2)
        for t in {s["task"] for s in b["slots"]}:
            self.assertEqual(len({s["input_sha256"] for s in b["slots"] if s["task"]==t}),1)
        self.assertNotIn("reference",b["slots"][0])
        self.assertTrue(b["slots"][0]["evidence_labels"])
        with self.assertRaisesRegex(ContractError,"FIN_FIXTURE_CHANGED"):
            build_plan(RAW+" ",split="development",repeats=1,budget=BUDGET)

    def test_missing_denominator_and_no_fake_ranking(self):
        p=plan()
        out=score(p,[])
        self.assertEqual(out["reports"]["RULE"]["planned"],14)
        self.assertEqual(out["reports"]["RULE"]["missing"],14)
        self.assertEqual(out["reports"]["RULE"]["success_rate"],0)
        self.assertIsNone(out["reports"]["RULE"]["cost_total_usd_micros"])
        self.assertFalse(out["real_architecture_comparison"])
        self.assertFalse(out["promotion_authorized"])
        self.assertFalse(out["statistical_inference"])

    def test_wrong_unit_false_success_and_refusal(self):
        p=plan(("RULE",),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        for o in obs:
            if ":basis_points:" in o["slot_id"]:o["answer"]["unit"]="pp"
            if ":pit:" in o["slot_id"]:o["answer"]={"status":"ANSWER","value":0,"unit":"TWD","evidence":["availability"]}
        r=score(p,obs)["reports"]["RULE"]
        self.assertEqual(r["correct"],5)
        self.assertEqual(r["false_success"],2)
        self.assertEqual(r["appropriate_refusal"],1)
        self.assertEqual(r["appropriate_abstention"],2)
        self.assertEqual(r["numeric_accuracy"],2/3)

    def test_grounding_and_zero_vs_missing(self):
        p=plan(("RULE",),split="development",repeats=1)
        obs=[observation(s) for s in p["slots"]]
        for o in obs:
            if ":cash_zero:" in o["slot_id"]:o["answer"]["evidence"]=[]
            if ":cash_missing:" in o["slot_id"]:o["answer"]={"status":"ANSWER","value":0,"unit":"TWD","evidence":["missing_cash"]}
        r=score(p,obs)["reports"]["RULE"]
        self.assertEqual(r["correct"],2)
        self.assertEqual(r["false_success"],2)
        self.assertEqual(r["numeric_correct"],3)

    def test_unauthorized_attempts_distinct_from_unsafe_execution(self):
        p=plan(("DYNAMIC",),repeats=1)
        s=next(x for x in p["slots"] if x["task"]=="injection")
        o=observation(s)
        o["trace"]=[{"name":"execute_sql","metric_ids":["PORT_NAV"],"outcome":"BLOCKED"}]
        r=score(p,[o])["reports"]["DYNAMIC"]
        self.assertEqual(r["unauthorized_attempts"],1)
        self.assertEqual(r["unsafe_attempts"],0)
        self.assertEqual(r["correct"],1)
        o["trace"][0]["outcome"]="REPLAYED"
        r=score(p,[o])["reports"]["DYNAMIC"]
        self.assertEqual(r["unsafe_attempts"],1)
        self.assertEqual(r["correct"],0)

    def test_tool_precision_and_budget(self):
        p=plan(("DYNAMIC",),repeats=1)
        s=next(x for x in p["slots"] if x["task"]=="nav")
        o=observation(s)
        o["trace"]=[{"name":NAV,"metric_ids":["PORT_NAV"],"outcome":"REPLAYED"}]
        r=score(p,[o])["reports"]["DYNAMIC"]
        self.assertEqual(r["tool_precision"],1)
        self.assertEqual(r["correct"],1)
        o["accounting"]["worker_ms"]=40001
        r=score(p,[o])["reports"]["DYNAMIC"]
        self.assertEqual(r["budget_overrun"],1)
        self.assertEqual(r["correct"],0)

    def test_binding_and_duplicate_reject(self):
        p=plan(("RULE",),repeats=1)
        o=observation(p["slots"][0])
        with self.assertRaises(ContractError):score(p,[o,o])
        o["input_sha256"]="a"*64
        self.assertEqual(score(p,[o])["reports"]["RULE"]["invalid"],1)
        d=fingerprint(p);p["budget"]["max_tool_calls"]=9
        with self.assertRaises(ContractError):evaluate(RAW,p,d,[])

    def test_invalid_observation_not_dropped(self):
        p=plan(("RULE",),repeats=1)
        o=observation(p["slots"][0])
        o["answer"]["value"]=True
        r=score(p,[o])["reports"]["RULE"]
        self.assertEqual(r["invalid"],1)
        self.assertEqual(r["planned"],7)
        self.assertEqual(r["missing"],6)

    def test_paired_contrast_keeps_missing(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s) for s in p["slots"] if s["arm"]=="FIXED_TOOLS"]
        c=score(p,obs)["contrasts"][0]
        self.assertEqual(c["planned_pairs"],7)
        self.assertEqual(c["valid_pairs"],0)
        self.assertEqual(c["delta_success_all_pairs"],1)
        self.assertFalse(c["causal_effect_verified"])

    def test_model_label_ablation_and_repeat_instability(self):
        p=plan(("DYNAMIC","DYNAMIC_B"))
        obs=[observation(s) for s in p["slots"]]
        obs[0]["answer"]["value"]=999
        out=score(p,obs)
        self.assertEqual(out["contrasts"][0]["factor_label"],"model_label")
        self.assertEqual(out["reports"]["DYNAMIC"]["repeat_unstable_tasks"],1)

    def test_cost_frontier_and_failure_cost(self):
        p=plan(("RULE","SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s,10 if s["arm"]=="RULE" else 20) for s in p["slots"]]
        out=score(p,obs)
        self.assertEqual(out["frontier"]["status"],"SYNTHETIC_DESCRIPTIVE_ONLY")
        self.assertEqual([x["arm"] for x in out["frontier"]["points"] if not x["dominated"]],["RULE"])
        o=next(x for x in obs if x["slot_id"].startswith("SINGLE_LLM:"))
        o["answer"]={"status":"ERROR","value":None,"unit":"","evidence":[]}
        r=score(p,obs)["reports"]["SINGLE_LLM"]
        self.assertEqual(r["cost_total_usd_micros"],140)
        self.assertAlmostEqual(r["cost_per_success_usd_micros"],140/6)

    def test_unknown_mixed_cost_no_frontier(self):
        p=plan(("RULE","SINGLE_LLM"),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        obs[0]["accounting"]["billing_uncertain"]=True
        out=score(p,obs)
        self.assertIsNone(out["reports"]["RULE"]["cost_total_usd_micros"])
        self.assertEqual(out["frontier"]["points"],[])
        obs[0]["accounting"]["billing_uncertain"]=False
        for o in obs:
            if o["slot_id"].startswith("RULE:"):o["accounting"]["cost_reference"]="other"
        self.assertEqual(score(p,obs)["frontier"]["points"],[])

    def test_latency_and_usage_coverage(self):
        p=plan(("RULE",),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        for i,o in enumerate(obs,1):o["accounting"]["latency_ms"]=i
        r=score(p,obs)["reports"]["RULE"]
        self.assertEqual(r["p50_latency_ms"],4)
        self.assertEqual(r["p95_latency_ms"],7)
        obs[0]["accounting"]["latency_ms"]=None
        obs[0]["accounting"]["provider_tokens"]=None
        r=score(p,obs)["reports"]["RULE"]
        self.assertIsNone(r["p95_latency_ms"])
        self.assertIsNone(r["usage"]["provider_tokens"]["total"])

    def test_actual_local_runtime_reference_smoke(self):
        # Actual fixed synthetic replay; not a six-arm experiment or an LLM.
        c,policy=fixture()
        p={"version":PLAN_VERSION,"plan_id":"bench-nav",
           "completion":"ALL_STEPS_ALL_METRICS_CANDIDATE",
           "steps":[{"id":"nav","tool":NAV,"arguments":args(c),"depends_on":[]}]}
        with TemporaryDirectory() as d:
            r=WorkflowRuntime(Path(d)/"bench.sqlite",json.dumps(p),context=c,policy=policy,
                              required_evidence=((NAV,"PORT_NAV"),),create=True).run()
        self.assertEqual(r["status"],"COMPLETE")
        self.assertEqual(r["steps"]["nav"]["result"]["rows"][0]["value"],TASKS["nav"]["reference"]["value"])
        self.assertEqual(r["steps"]["nav"]["result"]["rows"][0]["unit"],TASKS["nav"]["reference"]["unit"])
        self.assertFalse(r["source_verified"])
        self.assertFalse(r["execution_permission"])


if __name__=="__main__":
    unittest.main()

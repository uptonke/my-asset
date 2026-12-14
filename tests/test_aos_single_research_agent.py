"""End-to-end synthetic provider wire captures and actual fixed replay worker."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest

from aos.single_research_agent import (build_planner_request, run_research,
                                        revision_context, FIXTURE_MODEL)
from aos.external_adapters import build_payload
from aos.safe_function_calling import digest, Policy
from aos.provider_contract import ContractError
from aos.workflow_runtime import WorkflowRuntime
from aos.financial_benchmark import FIXTURE_PATH, build_plan, evaluate
from test_aos_safe_planning import fixture,args,NAV,PLAN_VERSION

MISSION = "fixture-research"


def plan(c,ids=("PORT_NAV",)):
    return {"version":PLAN_VERSION,"plan_id":MISSION,
            "completion":"ALL_STEPS_ALL_METRICS_CANDIDATE",
            "steps":[{"id":"nav","tool":NAV,"arguments":args(c,ids),"depends_on":[]}]}


def capture(request,p):
    text=json.dumps(p,separators=(",",":"))
    provider=request["model"]["provider"]
    rid=("resp_" if provider=="openai" else "msg_")+request["request_id"]
    if provider=="openai":
        body={"object":"response","id":rid,"model":FIXTURE_MODEL,
              "status":"completed","error":None,"incomplete_details":None,
              "output":[{"type":"message","role":"assistant","status":"completed",
                         "content":[{"type":"output_text","text":text,"annotations":[]}]}],
              "usage":{"input_tokens":20,"output_tokens":10,"total_tokens":30}}
    else:
        body={"type":"message","id":rid,"model":FIXTURE_MODEL,"role":"assistant",
              "stop_reason":"end_turn","stop_sequence":None,
              "content":[{"type":"text","text":text}],
              "usage":{"input_tokens":20,"cache_creation_input_tokens":0,
                       "cache_read_input_tokens":0,"output_tokens":10}}
    return {"request_sha256":digest(request),"payload_sha256":digest(build_payload(request,provider)),
            "response_id":rid,"http_status":200,"raw_body":json.dumps(body),"latency_ms":None}


class SingleAgentTests(unittest.TestCase):
    def setUp(self):
        self.c,self.policy=fixture()
        self.required=((NAV,"PORT_NAV"),)

    def request(self,provider="openai",max_revisions=0,prior=None):
        return build_planner_request(MISSION,context=self.c,policy=self.policy,
                  required_evidence=self.required,provider=provider,max_revisions=max_revisions,prior=prior)

    def run_agent(self,captures,provider="openai",max_revisions=0,expected=None):
        return run_research(MISSION,context=self.c,policy=self.policy,required_evidence=self.required,
                  provider=provider,captures=tuple(captures),max_revisions=max_revisions,
                  expected_capture_sha256=tuple(digest(x) for x in captures) if expected is None else expected)

    def test_two_wire_adapters_and_actual_worker(self):
        for provider in ("openai","anthropic"):
            cap=capture(self.request(provider),plan(self.c))
            out=self.run_agent([cap],provider)
            self.assertEqual(out["status"],"COMPLETE_SYNTHETIC_RESEARCH")
            self.assertEqual(out["evidence"][0]["row"]["value"],110)
            self.assertEqual(out["evidence"][0]["row"]["unit"],"TWD")
            self.assertEqual(out["evidence"][0]["row"]["source"]["as_of"],self.c.anchor_date)
            self.assertEqual(out["resources_reserved"]["calls"],1)
            self.assertEqual(out["actual_provider_calls"],0)
            self.assertIsNone(out["replay_cost_usd_micros"])
            self.assertEqual(out["replay_usage_totals"]["output_tokens"],10)
            self.assertFalse(out["source_verified"])
            self.assertFalse(out["execution_permission"])
            self.assertFalse(out["local_checkpoint_retained"])
            self.assertNotIn("raw_body",json.dumps(out))
            digest_claim=out.pop("report_sha256")
            self.assertEqual(digest_claim,digest(out))

    def test_missing_capture_and_unsupported_gemini(self):
        self.assertEqual(self.run_agent([])["reason"],"NO_PLANNER_CAPTURE")
        with self.assertRaisesRegex(ContractError,"AGENT_MISSION"):
            self.request("gemini")

    def test_capture_integrity_precedes_worker(self):
        cap=capture(self.request(),plan(self.c))
        with patch("aos.workflow_runtime._execute_step") as worker:
            with self.assertRaisesRegex(ContractError,"AGENT_CAPTURE_DIGEST"):
                self.run_agent([cap],expected=("a"*64,))
            worker.assert_not_called()

    def test_payload_and_request_binding(self):
        for key in ("request_sha256","payload_sha256"):
            cap=capture(self.request(),plan(self.c))
            cap[key]="a"*64
            with patch("aos.workflow_runtime._execute_step") as worker:
                out=self.run_agent([cap])
                self.assertEqual(out["reason"],"PLANNER_REJECTED")
                self.assertEqual(out["evidence"],[])
                worker.assert_not_called()

    def test_wrong_served_model_and_refusal(self):
        cap=capture(self.request(),plan(self.c))
        b=json.loads(cap["raw_body"]);b["model"]="different"
        cap["raw_body"]=json.dumps(b)
        self.assertEqual(self.run_agent([cap])["reason"],"PLANNER_REJECTED")
        b["model"]=FIXTURE_MODEL
        b["output"][0]["content"]=[{"type":"refusal","refusal":"fixture"}]
        cap["raw_body"]=json.dumps(b)
        self.assertEqual(self.run_agent([cap])["reason"],"PLANNER_REFUSAL")

    def test_plan_injection_and_required_evidence_denial(self):
        variants=[]
        p=plan(self.c);p["steps"][0]["tool"]="execute_sql";variants.append(p)
        p=plan(self.c);p["steps"][0]["arguments"]["metric_ids"]=["PORT_CASH"];variants.append(p)
        p=plan(self.c);p["steps"][0]["depends_on"]=["nav"];variants.append(p)
        p=plan(self.c);p["steps"][0]["python"]="print(1)";variants.append(p)
        p=plan(self.c);p["steps"][0]["arguments"]["source_manifest_sha256"]="a"*64;variants.append(p)
        with patch("aos.workflow_runtime._execute_step") as worker:
            for p in variants:
                out=self.run_agent([capture(self.request(),p)])
                self.assertEqual(out["status"],"ABSTAIN")
                self.assertEqual(out["evidence"],[])
            worker.assert_not_called()

    def test_partial_work_abstains_without_numeric_answer(self):
        cap=capture(self.request(),plan(self.c,("PORT_NAV","PORT_CASH")))
        out=self.run_agent([cap])
        self.assertEqual(out["status"],"ABSTAIN")
        self.assertEqual(out["reason"],"EVIDENCE_INCOMPLETE")
        self.assertEqual(out["evidence"],[])
        self.assertEqual(out["resources_reserved"]["calls"],1)
        self.assertEqual(out["revision_history"][0]["steps"][0]["status"],"PARTIAL")

    def test_actual_replanning_bound_to_prior_checkpoint(self):
        original=plan(self.c,("PORT_NAV","PORT_CASH"))
        with TemporaryDirectory() as d:
            rt=WorkflowRuntime(Path(d)/"prior.sqlite",json.dumps(original),context=self.c,
                       policy=self.policy,required_evidence=self.required,max_revisions=1,create=True)
            prior=revision_context(rt.run())
        caps=[capture(self.request(max_revisions=1),original),
              capture(self.request(max_revisions=1,prior=prior),plan(self.c))]
        out=self.run_agent(caps,max_revisions=1)
        self.assertEqual(out["status"],"COMPLETE_SYNTHETIC_RESEARCH")
        self.assertEqual(out["resources_reserved"]["calls"],2)
        self.assertEqual(out["revision_history"][0]["steps"][0]["status"],"PARTIAL")
        self.assertEqual(len(out["planner_receipts"]),2)
        wrong=deepcopy(prior);wrong["checkpoint_sha256"]="a"*64
        caps[1]=capture(self.request(max_revisions=1,prior=wrong),plan(self.c))
        out=self.run_agent(caps,max_revisions=1)
        self.assertEqual(out["reason"],"PLANNER_REJECTED")
        self.assertEqual(out["resources_reserved"]["calls"],1)
        self.assertEqual(out["evidence"],[])

    def test_replanning_cumulative_budget(self):
        self.policy=Policy((NAV,),1,2,10000,self.c.manifest_bytes)
        original=plan(self.c,("PORT_NAV","PORT_CASH"))
        with TemporaryDirectory() as d:
            rt=WorkflowRuntime(Path(d)/"prior.sqlite",json.dumps(original),context=self.c,
                       policy=self.policy,required_evidence=self.required,max_revisions=1,create=True)
            prior=revision_context(rt.run())
        out=self.run_agent([capture(self.request(max_revisions=1),original),
            capture(self.request(max_revisions=1,prior=prior),plan(self.c))],max_revisions=1)
        self.assertEqual(out["reason"],"PLAN_ADMISSION_BLOCKED")
        self.assertEqual(out["resources_reserved"]["calls"],1)
        self.assertEqual(out["evidence"],[])

    def test_unknown_usage_not_zero_and_extra_captures_unused(self):
        a=capture(self.request(max_revisions=1),plan(self.c))
        b=json.loads(a["raw_body"]);b.pop("usage");a["raw_body"]=json.dumps(b)
        extra=deepcopy(a);extra["request_sha256"]="a"*64
        out=self.run_agent([a,extra],max_revisions=1)
        self.assertEqual(out["status"],"COMPLETE_SYNTHETIC_RESEARCH")
        self.assertIsNone(out["replay_usage_totals"]["total_tokens"])
        self.assertEqual(out["capture_slots"],2)
        self.assertEqual(out["captures_consumed"],1)

    def test_parallel_policy_binding_and_overreported_tokens(self):
        cap=capture(self.request(),plan(self.c))
        with patch("aos.workflow_runtime._execute_step") as worker:
            out=run_research(MISSION,context=self.c,policy=self.policy,required_evidence=self.required,
                 provider="openai",captures=(cap,),expected_capture_sha256=(digest(cap),),max_parallel=2)
            self.assertEqual(out["reason"],"PLANNER_REJECTED")
            self.assertEqual(out["captures_consumed"],1)
            self.assertEqual(out["captures_normalized"],0)
            b=json.loads(cap["raw_body"]);b["usage"]["output_tokens"]=2049
            cap["raw_body"]=json.dumps(b)
            out=self.run_agent([cap])
            self.assertEqual(out["reason"],"PLANNER_REJECTED")
            self.assertEqual(out["evidence"],[])
            worker.assert_not_called()

    def test_runtime_storage_failure_abstains(self):
        cap=capture(self.request(),plan(self.c))
        with patch("aos.single_research_agent.WorkflowRuntime",side_effect=OSError("fixture secret")):
            out=self.run_agent([cap])
        self.assertEqual(out["reason"],"RUNTIME_BLOCKED")
        self.assertEqual(out["evidence"],[])
        self.assertIsNone(out["resources_reserved"])
        self.assertNotIn("fixture secret",json.dumps(out))

    def test_reference_benchmark_actual_projection(self):
        # Only one actual local runtime observation; all other slots remain missing.
        out=self.run_agent([capture(self.request(),plan(self.c))])
        raw=FIXTURE_PATH.read_text(encoding="utf-8")
        p=build_plan(raw,split="held_out_public",repeats=1,arms=("DYNAMIC",),
                budget={"max_tool_calls":4,"max_provider_tokens":1000,
                        "max_worker_ms":40000,"max_usd_micros":100})
        slot=next(s for s in p["slots"] if s["task"]=="nav")
        row=out["evidence"][0]["row"]
        # Explicit fixture label mapping, not proof of real financial grounding.
        obs={"slot_id":slot["id"],"input_sha256":slot["input_sha256"],
             "answer":{"status":"ANSWER","value":row["value"],"unit":row["unit"],
                       "evidence":["nav_receipt"]},
             "trace":[{"name":NAV,"metric_ids":[row["id"]],"outcome":"REPLAYED"}],
             "accounting":{"provider_tokens":out["replay_usage_totals"]["total_tokens"],
                           "worker_ms":out["resources_reserved"]["worker_ms_reserved"],
                           "latency_ms":None,"cost_basis":"UNKNOWN","cost_usd_micros":None,
                           "cost_reference":None,"billing_uncertain":False}}
        report=evaluate(raw,p,digest(p),[obs])
        self.assertEqual(report["reports"]["DYNAMIC"]["correct"],1)
        self.assertEqual(report["reports"]["DYNAMIC"]["missing"],6)
        self.assertIsNone(report["reports"]["DYNAMIC"]["cost_total_usd_micros"])
        self.assertFalse(report["real_architecture_comparison"])


if __name__=="__main__":
    unittest.main()

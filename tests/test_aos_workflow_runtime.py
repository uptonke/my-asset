"""Isolated POSIX SQLite + real fixed worker; no production services."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import json
import sqlite3
import unittest
from unittest.mock import patch

from aos.provider_contract import ContractError
from aos.safe_function_calling import Policy
from aos.workflow_runtime import WorkflowRuntime, _execute_step
from test_aos_safe_planning import fixture, args, NAV, PERF, PLAN_VERSION


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.c,_=fixture()
        self.policy=Policy((NAV,PERF),8,16,80000,self.c.manifest_bytes*8)
        self.required=((NAV,"PORT_NAV"),)
        self.plan={"version":PLAN_VERSION,"plan_id":"fixture-runtime",
                   "completion":"ALL_STEPS_ALL_METRICS_CANDIDATE",
                   "steps":[{"id":"a","tool":NAV,"arguments":args(self.c),"depends_on":[]}]}

    def runtime(self,create=True,**kw):
        return WorkflowRuntime(self.path,json.dumps(self.plan),context=self.c,policy=self.policy,
                               required_evidence=self.required,max_parallel=2,max_revisions=2,
                               create=create,**kw)

    def add_optional(self,dependency=None):
        self.plan["steps"].append({"id":"b","tool":NAV,
                                    "arguments":args(self.c,("PORT_CASH",)),
                                    "depends_on":dependency or []})

    def test_complete_and_reopen_no_replay(self):
        r=self.runtime()
        x=r.run()
        self.assertEqual(x["status"],"COMPLETE")
        self.assertTrue(x["completion_satisfied"])
        self.assertFalse(x["source_verified"])
        self.assertFalse(x["execution_permission"])
        self.assertEqual(x["steps"]["a"]["result"]["rows"][0]["value"],110)
        with patch("aos.workflow_runtime._execute_step") as worker:
            y=self.runtime(False,expected_checkpoint_sha256=x["checkpoint_sha256"]).run()
            worker.assert_not_called()
        self.assertEqual(x,y)

    def test_dependency_failure_abstains(self):
        self.add_optional()
        self.plan["steps"][0]["depends_on"]=["b"]
        r=self.runtime()
        x=r.run()
        self.assertEqual(x["status"],"INCOMPLETE")
        self.assertEqual(x["steps"]["b"]["status"],"UNAVAILABLE")
        self.assertEqual(x["steps"]["a"]["status"],"SKIPPED_DEPENDENCY")
        self.assertEqual(x["resources_reserved"]["calls"],1)
        self.assertTrue(x["abstain"])

    def test_parallel_wave_and_deterministic_order(self):
        self.add_optional()
        self.plan["steps"].reverse()
        r=self.runtime()
        x=r.advance()
        self.assertEqual(x["order"],["a","b"])
        self.assertEqual(x["status"],"INCOMPLETE")
        self.assertEqual(x["resources_reserved"]["calls"],2)
        self.assertEqual(x["steps"]["a"]["status"],"SUCCEEDED")
        self.assertEqual(x["steps"]["b"]["status"],"UNAVAILABLE")

    def test_resume_after_checkpoint(self):
        self.add_optional(["a"])
        r=self.runtime()
        x=r.advance()
        self.assertEqual(x["status"],"RUNNING")
        self.assertEqual(x["resources_reserved"]["calls"],1)
        y=self.runtime(False,expected_checkpoint_sha256=x["checkpoint_sha256"]).run()
        self.assertEqual(y["resources_reserved"]["calls"],2)
        self.assertEqual(y["steps"]["a"],x["steps"]["a"])

    def test_concurrent_claim_and_cancel(self):
        self.add_optional(["a"])
        r=self.runtime()
        other=self.runtime(False)
        entered,release=Event(),Event()
        def delayed(*a):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture timeout")
            return _execute_step(*a)
        with patch("aos.workflow_runtime._execute_step",side_effect=delayed) as worker:
            with ThreadPoolExecutor(max_workers=1) as pool:
                f=pool.submit(r.advance)
                try:
                    self.assertTrue(entered.wait(5))
                    x=other.advance()
                    self.assertEqual(x["status"],"IN_FLIGHT")
                    self.assertEqual(x["resources_reserved"]["calls"],1)
                    self.assertEqual(other.cancel()["status"],"IN_FLIGHT")
                finally:
                    release.set()
                self.assertEqual(f.result(timeout=15)["status"],"CANCELLED")
            self.assertEqual(other.run()["status"],"CANCELLED")
            self.assertEqual(worker.call_count,1)

    def test_cancel_before_worker(self):
        r=self.runtime()
        with patch("aos.workflow_runtime._execute_step") as worker:
            self.assertEqual(r.cancel()["status"],"CANCELLED")
            self.assertEqual(r.run()["resources_reserved"]["calls"],0)
            worker.assert_not_called()

    def test_interrupted_claim_never_retried(self):
        r=self.runtime()
        with patch("aos.workflow_runtime._execute_step",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                r.advance()
        other=self.runtime(False)
        x=other.snapshot()
        self.assertEqual(x["status"],"IN_FLIGHT")
        with patch("aos.workflow_runtime._execute_step") as worker:
            self.assertEqual(other.run()["status"],"IN_FLIGHT")
            worker.assert_not_called()
        with self.assertRaisesRegex(ContractError,"RUNTIME_CLAIM_MISMATCH"):
            other.abandon_interrupted_claim(expected_claim_id="wrong")
        y=other.abandon_interrupted_claim(expected_claim_id=x["claim"]["id"])
        self.assertEqual(y["status"],"INTERRUPTED")
        self.assertEqual(y["resources_reserved"]["calls"],1)
        self.assertEqual(y["steps"]["a"]["status"],"UNKNOWN")
        with self.assertRaisesRegex(ContractError,"REPLAN_NOT_ALLOWED"):
            other.replan(json.dumps(self.plan))

    def test_replan_keeps_success_and_budget(self):
        self.add_optional()
        r=self.runtime()
        x=r.run()
        self.assertEqual(x["status"],"INCOMPLETE")
        alt=deepcopy(self.plan)
        alt["steps"][1]={"id":"c","tool":PERF,"arguments":args(self.c,("RET_DIETZ",)),
                         "depends_on":["a"]}
        y=r.replan(json.dumps(alt))
        self.assertEqual(y["steps"]["a"]["status"],"CACHED")
        self.assertEqual(y["resources_reserved"]["calls"],2)
        z=r.run()
        self.assertEqual(z["resources_reserved"]["calls"],3)
        self.assertEqual(z["status"],"INCOMPLETE")
        self.assertEqual(len(r.history()),2)
        self.assertEqual(r.history()[0]["steps"]["b"]["status"],"UNAVAILABLE")
        self.assertEqual(r.history()[0]["steps"]["a"]["receipt"],z["steps"]["a"]["receipt"])
        with self.assertRaisesRegex(ContractError,"REPLAN_LOOP"):
            r.replan(json.dumps(self.plan))

    def test_replan_success_after_optional_worker_fault(self):
        self.plan["steps"]=[{"id":"a","tool":NAV,
          "arguments":args(self.c,("PORT_NAV","PORT_CASH")),"depends_on":[]}]
        r=self.runtime()
        self.assertEqual(r.run()["status"],"INCOMPLETE")
        alt=deepcopy(self.plan)
        alt["steps"][0]["arguments"]=args(self.c)
        self.assertEqual(r.replan(json.dumps(alt))["status"],"RUNNING")
        x=r.run()
        self.assertEqual(x["status"],"COMPLETE")
        self.assertEqual(x["resources_reserved"]["calls"],2)
        self.assertEqual(r.history()[0]["steps"]["a"]["status"],"PARTIAL")

    def test_replan_cannot_drop_requirement_or_repeat_failure(self):
        self.add_optional()
        r=self.runtime()
        r.run()
        alt=deepcopy(self.plan);alt["steps"]=alt["steps"][1:]
        with self.assertRaisesRegex(ContractError,"PLAN_EVIDENCE_MISSING"):
            r.replan(json.dumps(alt))
        alt=deepcopy(self.plan)
        alt["steps"][1]["id"]="renamed"
        alt["steps"].append({"id":"new","tool":PERF,"arguments":args(self.c,("RET_DIETZ",)),
                             "depends_on":[]})
        with self.assertRaisesRegex(ContractError,"REPLAN_REPEAT_ATTEMPT"):
            r.replan(json.dumps(alt))

    def test_replan_cumulative_budget(self):
        self.policy=Policy((NAV,PERF),1,4,10000,self.c.manifest_bytes)
        self.plan["steps"][0]["arguments"]=args(self.c,("PORT_NAV","PORT_CASH"))
        r=self.runtime()
        self.assertEqual(r.run()["status"],"INCOMPLETE")
        alt=deepcopy(self.plan);alt["steps"][0]["arguments"]=args(self.c)
        with self.assertRaisesRegex(ContractError,"SAFETY_BUDGET"):
            r.replan(json.dumps(alt))

    def test_replan_revision_limit(self):
        self.add_optional()
        r=self.runtime()
        r.run()
        for i,ids in enumerate((("RET_DIETZ",),("RET_MWR",)),1):
            alt=deepcopy(self.plan)
            alt["steps"][1]={"id":f"new{i}","tool":PERF,"arguments":args(self.c,ids),
                             "depends_on":["a"]}
            self.assertEqual(r.replan(json.dumps(alt))["revision"],i)
            self.assertEqual(r.run()["status"],"INCOMPLETE")
        with self.assertRaisesRegex(ContractError,"REPLAN_NOT_ALLOWED"):
            r.replan(json.dumps(self.plan))

    def test_no_worker_if_claim_checkpoint_cannot_commit(self):
        r=self.runtime()
        with patch("aos.answer_ledger.MAX_EVENTS",1):
            with patch("aos.workflow_runtime._execute_step") as worker:
                with self.assertRaisesRegex(ContractError,"LEDGER_RETENTION_LIMIT"):
                    r.advance()
                worker.assert_not_called()
        self.assertEqual(r.snapshot()["resources_reserved"]["calls"],0)
        self.assertEqual(r.snapshot()["status"],"RUNNING")

    def test_checkpoint_and_binding_tamper(self):
        r=self.runtime()
        initial=r.snapshot()["checkpoint_sha256"]
        r.run()
        with self.assertRaisesRegex(ContractError,"RUNTIME_CHECKPOINT_MISMATCH"):
            self.runtime(False,expected_checkpoint_sha256=initial)
        self.plan["plan_id"]="different"
        with self.assertRaisesRegex(ContractError,"RUNTIME_BINDING"):
            self.runtime(False)
        self.plan["plan_id"]="fixture-runtime"
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE snapshots SET body='{}' WHERE seq=1")
        with self.assertRaisesRegex(ContractError,"LEDGER_CHECKSUM"):
            self.runtime(False)


if __name__=="__main__":
    unittest.main()

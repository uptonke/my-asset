import sys
import unittest
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from perf_publisher_recovery_v103 import WORKFLOW_PATHS, terminal_witness, recover_explicitly, recover_v110, propose_retirement_v112, propose_terminal_v112

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.claim={"run_id":42,"attempt":2,"head_sha":"a"*40}
        self.run={"id":42,"run_attempt":2,"head_sha":"a"*40,"head_branch":"main","path":".github/workflows/update-private-performance-attribution.yml","event":"workflow_dispatch","status":"completed","conclusion":"failure","updated_at":"2026-12-16T00:00:00Z"}
        self.now=datetime(2026,12,16,0,1,tzinfo=timezone.utc)
        self.calls=[]
        self.result=True
    def reader(self,token,run):
        self.assertEqual((token,run),("synthetic-read",42))
        return self.run
    def rpc(self,name,args):
        self.calls.append((name,args))
        return self
    def execute(self):return SimpleNamespace(data=self.result)
    def recover(self,approved=True):
        return recover_explicitly(self.claim,"synthetic-read",self,approved=approved,read_run=self.reader,now=self.now)
    def test_exact_terminal_witness_and_single_write(self):
        self.assertTrue(self.recover())
        self.assertEqual(self.calls,[("perf_recover_publisher_v103",{"p_run":42,"p_attempt":2,"p_head":"a"*40,"p_terminal":"failure","p_terminal_at":"2026-12-16T00:00:00Z"})])
    def test_no_automatic_recovery(self):
        with self.assertRaisesRegex(RuntimeError,"NOT_APPROVED"):self.recover(False)
        self.assertEqual(self.calls,[])
    def test_wrong_run_attempt_branch_path_status_or_time(self):
        for k,v in {"id":43,"run_attempt":3,"head_sha":"b"*40,"head_branch":"other","path":".github/workflows/unrelated.yml","event":"pull_request","status":"in_progress","conclusion":None,"updated_at":"2026-12-17T00:00:00Z"}.items():
            with self.subTest(k=k):
                old=self.run[k];self.run[k]=v
                with self.assertRaises(RuntimeError):self.recover()
                self.run[k]=old
        self.assertEqual(self.calls,[])
    def test_ambiguous_write_not_retried(self):
        self.result=None
        with self.assertRaisesRegex(RuntimeError,"UNCONFIRMED"):self.recover()
        self.assertEqual(len(self.calls),1)
    def test_tracked_workflow_entrypoints(self):
        canonical=".github/workflows/update-private-performance-attribution.yml"
        wrappers=set()
        direct=set()
        for p in (ROOT/".github/workflows").iterdir():
            if p.suffix not in (".yml",".yaml"):continue
            source=p.read_text()
            rel=p.relative_to(ROOT).as_posix()
            if re.search(r"(?m)^\s*uses:\s*\./\.github/workflows/update-private-performance-attribution\.yml\s*(?:#.*)?$",source):wrappers.add(rel)
            if re.search(r"(?m)^\s*(?:run:\s*)?python(?:3)?\s+scripts/build_performance_attribution\.py(?:\s|$)",source):direct.add(rel)
        self.assertEqual(wrappers,WORKFLOW_PATHS-{canonical})
        self.assertEqual(direct,{canonical})
        source=(ROOT/canonical).read_text()
        switch="${{ vars.PERF_PUBLISHER_STRICT_V110 || 'false' }}"
        self.assertIn("PERF_PUBLISHER_STRICT_V110: "+switch,source)
        self.assertIn("PERF_PUBLISHER_COORDINATION_V103: "+switch,source)
        for rel in wrappers:
            wrapper=(ROOT/rel).read_text()
            self.assertNotIn("PERF_PUBLISHER_COORDINATION_V103:",wrapper)
            self.assertNotIn("PERF_PUBLISHER_STRICT_V110:",wrapper)

    def test_v110_recovery_reads_exact_attempt_and_single_atomic_rpc(self):
        def reader(token,run,attempt):
            self.assertEqual((token,run,attempt),("synthetic-read",42,2))
            return self.run
        self.assertTrue(recover_v110(self.claim,"synthetic-read",self,approved=True,read_attempt=reader,now=self.now))
        self.assertEqual(self.calls,[("perf_recover_publisher_v110",{"p_run":42,"p_attempt":2,"p_head":"a"*40,"p_terminal":"failure","p_terminal_at":"2026-12-16T00:00:00Z"})])
        self.calls.clear()
        self.run["run_attempt"]=3
        with self.assertRaisesRegex(RuntimeError,"TERMINAL_UNCONFIRMED"):
            recover_v110(self.claim,"synthetic-read",self,approved=True,read_attempt=reader,now=self.now)
        self.assertEqual(self.calls,[])
        self.run["run_attempt"]=2
        self.result=None
        with self.assertRaisesRegex(RuntimeError,"UNCONFIRMED"):
            recover_v110(self.claim,"synthetic-read",self,approved=True,read_attempt=reader,now=self.now)
        self.assertEqual(len(self.calls),1)
    def test_v110_no_approval_means_no_read_or_write(self):
        with self.assertRaisesRegex(RuntimeError,"NOT_APPROVED"):
            recover_v110(self.claim,"synthetic-read",self,approved=False,read_attempt=lambda *args:self.fail("read"),now=self.now)
        self.assertEqual(self.calls,[])

    def test_v112_retirement_proposes_only_complete_zero_match(self):
        req="12345678-1234-1234-1234-123456789abc";proposal="12345678-1234-1234-1234-123456789abd"
        def submit(listing,approved=True):
            return propose_retirement_v112(req,proposal,"2026-12-15T23:00:00Z","synthetic-read",self,approved=approved,read_listing=lambda *args:listing,now=self.now)
        for listing in ({"total_count":101,"workflow_runs":[]},{"total_count":1,"workflow_runs":[]},{"total_count":1,"workflow_runs":[{"id":42,"display_title":"PERF control "+req}]}):
            with self.assertRaises(RuntimeError):submit(listing)
        with self.assertRaisesRegex(RuntimeError,"NOT_APPROVED"):submit({},False)
        self.assertEqual(self.calls,[])
        proof=submit({"total_count":0,"workflow_runs":[]})
        self.assertEqual(self.calls[0][0],"perf_propose_reconcile_v112")
        self.assertEqual(self.calls[0][1]["p_evidence"],proof["evidence_sha256"])
        self.assertEqual(self.calls[0][1]["p_kind"],"RETIRE_UNOBSERVED")
        self.assertEqual(len(self.calls),1)
    def test_v112_terminal_proposal_requires_correlated_attempt(self):
        req="12345678-1234-1234-1234-123456789abc";proposal="12345678-1234-1234-1234-123456789abd"
        self.run.update(display_title="PERF control "+req,actor={"id":9},triggering_actor={"id":9})
        def submit():
            return propose_terminal_v112(req,proposal,self.claim,"synthetic-read",self,approved=True,dispatch_actor=9,read_attempt=lambda *args:self.run,now=self.now)
        self.run["triggering_actor"]={"id":10}
        with self.assertRaisesRegex(RuntimeError,"RUN_MISMATCH"):submit()
        self.assertEqual(self.calls,[])
        self.run["triggering_actor"]={"id":9}
        proof=submit()
        self.assertEqual(self.calls[0][0],"perf_propose_reconcile_v112")
        self.assertEqual(self.calls[0][1]["p_attempt"],2)
        self.assertEqual(self.calls[0][1]["p_evidence"],proof["evidence_sha256"])

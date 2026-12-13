"""Final acceptance: isolated synthetic faults, no production access."""
import os
import sys
import unittest
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import agent_research_telemetry_v1861 as telemetry

ENV={"CRO_COUNTERFACTUAL_OWNER_UID":"11111111-1111-4111-8111-111111111111",
     "GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1","GITHUB_EVENT_NAME":"workflow_run",
     "AGENT_SHADOW_DRY_RUN":"true","AGENT_SHADOW_REFRESH_SOURCES":"false",
     "SUPABASE_URL":"https://example.invalid","SUPABASE_SERVICE_ROLE_KEY":"synthetic-only"}
class FinalAcceptance(unittest.TestCase):
    def client(self):
        client=MagicMock()
        table=client.table.return_value
        query=table.select.return_value
        query.eq.return_value=query
        query.limit.return_value.execute.return_value.data=[]
        return client,table,query
    def test_database_preflight_unavailable(self):
        client,table,query=self.client()
        query.limit.return_value.execute.side_effect=ConnectionError("synthetic outage")
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,{"supabase":SimpleNamespace(create_client=Mock(return_value=client))}),patch.object(telemetry.subprocess,"run") as worker:
            with self.assertRaises(ConnectionError):
                telemetry.main("SHADOW")
            worker.assert_not_called()
            table.insert.assert_not_called()
            self.assertEqual(query.limit.return_value.execute.call_count,1)
    def test_claim_write_ambiguous_stops_worker(self):
        client,table,query=self.client()
        table.insert.return_value.execute.side_effect=TimeoutError("synthetic ambiguous commit")
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,{"supabase":SimpleNamespace(create_client=Mock(return_value=client))}),patch("agent_evidence_autonomous_guard_v1910.slot",return_value="2026-12-12"),patch.object(telemetry.subprocess,"run") as worker:
            with self.assertRaises(TimeoutError):
                telemetry.main("SHADOW")
            worker.assert_not_called()
            self.assertEqual(table.insert.call_count,1)
    def test_worker_timeout_persists_failed_receipt_no_retry(self):
        client,table,query=self.client()
        table.insert.side_effect=lambda row: SimpleNamespace(execute=lambda:SimpleNamespace(data=[row]))
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,{"supabase":SimpleNamespace(create_client=Mock(return_value=client))}),patch("agent_evidence_autonomous_guard_v1910.slot",return_value="2026-12-12"),patch("agent_evidence_autonomous_guard_v1910.claim_slot",return_value=True),patch.object(telemetry.subprocess,"run",side_effect=subprocess.TimeoutExpired(["worker"],900)) as worker:
            self.assertEqual(telemetry.main("SHADOW"),1)
            self.assertEqual(worker.call_count,1)
            row=table.insert.call_args.args[0]
            self.assertEqual(row["status"],"FAILED")
            self.assertEqual(row["reason"],"WORKER_TIMEOUT")
            self.assertEqual(row["autonomous_guard_v1910"]["status"],"WORKER_FAILED_OR_BLOCKED")
    def test_release_gate_pending_with_missing_live_evidence(self):
        from agent_release_gate_v200_rc2 import evaluate,GATES
        sha="0eecca9a6c693a9a166b645b4bacec9cab9ecb3f"
        m={"version":"AGENT_2.0.0_RC2","commit":sha,"research_only":True,
           **{k:False for k in ("execution_permission","ranking_permission","ledger_write_permission","pit_permission","provider_permission")},
           "gates":{k:{"status":"PENDING","reference":"","reviewed":False} for k in GATES}}
        r=evaluate(m,sha)
        self.assertEqual(r["status"],"PENDING")
        self.assertFalse(r["release_authorized"])
if __name__=="__main__":
    unittest.main()

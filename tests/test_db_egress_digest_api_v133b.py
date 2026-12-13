"""Offline source-integrity acceptance tests; no real credentials."""
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))


class DigestAuditTests(unittest.TestCase):
    def setUp(self):
        # Use the actual audit with a minimal isolated dependency module.
        import importlib.util
        stub=types.ModuleType("build_performance_attribution")
        stub.CHUNK_BYTES=1_000_000
        stub.MAX_CHUNKS=128
        stub.MAX_DETAIL_BYTES=64_000_000
        stub.ReadbackRetryBudget=MagicMock()
        stub.read_chunk=MagicMock()
        stub.readback_chunk_digests=MagicMock()
        spec=importlib.util.spec_from_file_location("digest_audit_isolated",ROOT/"scripts/db_digest_api_acceptance_v133b.py")
        self.mod=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{"build_performance_attribution":stub}):
            spec.loader.exec_module(self.mod)
        self.client=MagicMock()
        self.detail={"version":"v1","status":"RESEARCH_ONLY","research_only":True,"execution_permission":False}
        self.body=json.dumps(self.detail)
        data=self.body.encode("utf-8")
        self.m=dict(self.detail,storage="SPLIT_V1",detail_format="CHUNKED_JSON_V1",
                    report_id="11111111-1111-4111-8111-111111111111",part_count=1,
                    detail_bytes=len(data),detail_sha256=hashlib.sha256(data).hexdigest())
        self.client.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data={"econ":self.m}
        self.client.rpc.return_value.execute.return_value.data=None
        self.mod.read_chunk.return_value=self.body

    def test_success(self):
        self.mod.audit(self.client)
        self.mod.readback_chunk_digests.assert_called_once()

    def test_corruption_blocks(self):
        self.mod.read_chunk.return_value=self.body+" "
        with self.assertRaises(ValueError):
            self.mod.audit(self.client)
        self.mod.readback_chunk_digests.assert_not_called()

    def test_changed_manifest_blocks(self):
        with patch.object(self.mod,"manifest",side_effect=[self.m,{**self.m,"report_id":"22222222-2222-4222-8222-222222222222"}]):
            with self.assertRaisesRegex(ValueError,"CURRENT_MANIFEST_CHANGED"):
                self.mod.audit(self.client)

    def test_out_of_range_blocks(self):
        self.client.rpc.return_value.execute.return_value.data={"unexpected":True}
        with self.assertRaisesRegex(ValueError,"OUT_OF_RANGE_NOT_BLOCKED"):
            self.mod.audit(self.client)


if __name__=="__main__":
    unittest.main()

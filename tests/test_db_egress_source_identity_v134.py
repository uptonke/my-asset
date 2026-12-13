"""Offline DB 1.3.4 source identity contract; no credentials or live data."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("source_identity",ROOT/"scripts/db_source_identity_v134.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class SourceIdentityTests(unittest.TestCase):
    def setUp(self):
        self.parent={"report_id":"synthetic","engine_version":"v1","generated_at":"now",
            "execution_permission":False,
            "production_diagnostics":{"source_fingerprint":"a"*64},
            "financial_econometrics":{"report_id":"synthetic","detail_sha256":"b"*64,
                "research_only":True,"execution_permission":False}}
        self.row={"ledger_data":[],"history_data":[],"attribution_benchmark_policy":None,
                  "performance_attribution":self.parent}
        self.identity={"report_id":"synthetic","engine_version":"v1","generated_at":"now",
                       "source_fingerprint":"a"*64,"detail_sha256":"b"*64,"source_sha256":"c"*64}
        self.initial={"version":mod.VERSION,"identity":self.identity,"source":self.row}
        self.light={"version":mod.VERSION,"identity":self.identity}
        self.client=Mock()
        self.response=self.client.rpc.return_value.execute.return_value
        self.response.data=deepcopy(self.initial)
        self.full=Mock(return_value=deepcopy(self.row))

    def snapshot(self):
        result=mod.SourceSnapshot(self.client)
        self.response.data=deepcopy(self.light)
        return result

    def test_atomic_initial_and_light_recheck(self):
        snap=self.snapshot()
        self.assertTrue(snap.matches(self.client,snap.row))
        self.assertEqual(self.client.rpc.call_count,2)
        self.assertEqual(self.client.rpc.call_args_list[0].args,
                         ("db_research_source_v134",{"p_row_id":1,"p_include_source":True}))
        self.assertEqual(self.client.rpc.call_args_list[1].args,
                         ("db_research_source_v134",{"p_row_id":1,"p_include_source":False}))

    def test_changed_token_blocks(self):
        snap=self.snapshot()
        self.response.data["identity"]["source_sha256"]="d"*64
        self.assertFalse(snap.matches(self.client,snap.row))

    def test_local_mutation_blocks_without_network(self):
        snap=self.snapshot()
        snap.row["ledger_data"].append({"test":1})
        self.assertFalse(snap.matches(self.client,snap.row))
        self.assertEqual(self.client.rpc.call_count,1)

    def test_parity(self):
        snap=self.snapshot()
        self.assertTrue(snap.compare_full(self.client,snap.row,self.full))
        self.full.assert_called_once_with(self.client)

    def test_disagreement_both_directions(self):
        snap=self.snapshot()
        self.full.return_value["history_data"].append(1)
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_PARITY_MISMATCH"):
            snap.compare_full(self.client,snap.row,self.full)
        self.full.return_value=deepcopy(self.row)
        self.response.data["identity"]["source_sha256"]="d"*64
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_PARITY_MISMATCH"):
            snap.compare_full(self.client,snap.row,self.full)

    def test_missing_or_unbound_initial_packet(self):
        for bad in (None, self.light, {**self.initial,"identity":{**self.identity,"report_id":"other"}},
                    {**self.initial,"source":{k:v for k,v in self.row.items() if k!="history_data"}}):
            with self.subTest(bad=bad):
                self.response.data=deepcopy(bad)
                with self.assertRaises(ValueError):
                    mod.SourceSnapshot(self.client)

    def test_light_response_must_not_contain_source(self):
        snap=self.snapshot()
        self.response.data=deepcopy(self.initial)
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_PACKET_INVALID"):
            snap.matches(self.client,snap.row)

    def test_rpc_error_does_not_fallback(self):
        snap=self.snapshot()
        self.client.rpc.side_effect=TimeoutError
        with self.assertRaises(TimeoutError):
            snap.compare_full(self.client,snap.row,self.full)
        self.full.assert_not_called()


if __name__=="__main__":
    unittest.main()
